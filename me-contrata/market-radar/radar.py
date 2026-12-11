"""Market Radar #001: coleta, validação da taxonomia e marcação. Só biblioteca padrão.

    python radar.py collect  <pasta-de-saida>
    python radar.py validate <skills.yaml>
    python radar.py mark     <snapshot.json> <skills.yaml> <pasta-de-saida>

Os textos dos anúncios nunca entram em repositório: o script se recusa a gravar
em uma pasta versionada.
"""
import csv
import datetime as dt
import hashlib
import json
import pathlib
import re
import subprocess
import sys
import unicodedata

WINDOW = ("2025-12-11", "2026-12-10")  # criação da issue, UTC, inclusive
BOARDS = {"DevOps-Brasil/Vagas": "tudo", "backend-br/vagas": "titulo", "nerdzao/vagas": "titulo"}
INFRA_TITLE = (
    r"devops|devsecops|sre|site reliability|cloud|infra|infraestrutura|infrastructure|"
    r"platform|plataforma|plataformas|kubernetes|observabilidade|observability|mlops|finops"
)
REPOST_DAYS = 60
NEAR_COPY = 0.9  # fração de palavras em comum para sinalizar texto quase idêntico

QUERY = """query($q: String!, $cursor: String) {
  search(query: $q, type: ISSUE, first: 100, after: $cursor) {
    issueCount
    pageInfo { hasNextPage endCursor }
    nodes { ... on Issue { number title body url createdAt state author { login } labels(first: 20) { nodes { name } } } }
  }
}"""


# ---------------------------------------------------------------- utilidades

def gh(*args):
    done = subprocess.run(["gh", "api", *args], capture_output=True, text=True, encoding="utf-8", timeout=90)
    if done.returncode:
        raise RuntimeError(done.stderr.strip()[:300])
    return json.loads(done.stdout)


def normalize(text):
    """Sem acentos, minúsculas, espaços colapsados."""
    decomposed = unicodedata.normalize("NFKD", text)
    plain = "".join(c for c in decomposed if not unicodedata.combining(c))
    return " ".join(plain.casefold().split())


def term(alias_or_regex, literal=True):
    body = re.escape(normalize(alias_or_regex)) if literal else alias_or_regex
    return re.compile(rf"(?<![a-z0-9])(?:{body})(?![a-z0-9])")


def dumps(data):
    return json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True) + "\n"


def safe_output(folder):
    """Recusa gravar em pasta de um repositório que não esteja ignorada pelo git."""
    folder = pathlib.Path(folder).resolve()
    folder.mkdir(parents=True, exist_ok=True)
    probe = subprocess.run(["git", "-C", str(folder), "rev-parse", "--is-inside-work-tree"], capture_output=True)
    if probe.returncode == 0:
        ignored = subprocess.run(["git", "-C", str(folder), "check-ignore", "-q", "probe.json"], capture_output=True)
        if ignored.returncode != 0:
            sys.exit(f"Recusado: {folder} é versionada. Use uma pasta fora do repositório ou ignorada.")
    return folder


# ---------------------------------------------------------------- coleta

def author_key(login):
    """A concentração só precisa distinguir autores; o login não é guardado."""
    return hashlib.sha256(login.encode()).hexdigest()[:12] if login else "desconhecido"


def collect(out_dir):
    out = safe_output(out_dir)
    issues, queries, licenses = [], {}, {}
    for repo in BOARDS:
        queries[repo] = f"repo:{repo} is:issue created:{WINDOW[0]}..{WINDOW[1]}"
        licence = gh(f"repos/{repo}/license")
        licenses[repo] = {"spdx": licence["license"]["spdx_id"], "sha": licence["sha"]}
        cursor, found, total = None, 0, 0
        while True:
            args = ["graphql", "-f", f"query={QUERY}", "-f", f"q={queries[repo]}"]
            if cursor:
                args += ["-f", f"cursor={cursor}"]
            page = gh(*args)["data"]["search"]
            total = page["issueCount"]
            for node in page["nodes"]:
                found += 1
                issues.append({
                    "repo": repo, "number": node["number"], "url": node["url"], "title": node["title"],
                    "body": node["body"] or "", "created_at": node["createdAt"], "state": node["state"],
                    "author_key": author_key((node["author"] or {}).get("login")),
                    "labels": sorted(label["name"] for label in node["labels"]["nodes"]),
                })
            if not page["pageInfo"]["hasNextPage"]:
                break
            cursor = page["pageInfo"]["endCursor"]
        if found != total:
            sys.exit(f"{repo}: a busca informou {total} issues e devolveu {found}. Coleta incompleta.")
    issues.sort(key=lambda i: (i["repo"], i["number"]))
    snapshot = dumps({"window": WINDOW, "issues": issues}).encode()
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    target = out / f"snapshot-{now[:10]}.json"
    target.write_bytes(snapshot)
    manifest = {
        "collected_at": now, "window": WINDOW, "queries": queries, "licenses": licenses,
        "snapshot_sha256": hashlib.sha256(snapshot).hexdigest(),
    }
    (out / "manifesto.json").write_bytes(dumps(manifest).encode())
    print(f"{len(issues)} issues em {target}")
    return target


# ---------------------------------------------------------------- taxonomia

def load_skills(path):
    """skills.yaml usa o subconjunto JSON do YAML, com comentários em linhas próprias."""
    lines = pathlib.Path(path).read_text(encoding="utf-8").splitlines()
    return json.loads("\n".join(line for line in lines if not line.lstrip().startswith("#")))


def validate_skills(data):
    errors, ids, aliases = [], set(), {}
    if data.get("schema_version") != 1:
        errors.append("schema_version deve ser 1")
    for skill in data.get("skills", []):
        sid = skill.get("id", "")
        if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", sid):
            errors.append(f"id inválido: {sid!r}")
        if sid in ids:
            errors.append(f"id repetido: {sid}")
        ids.add(sid)
        if not skill.get("name"):
            errors.append(f"{sid}: sem name")
        unknown = set(skill) - {"id", "name", "aliases", "deprecated_by"}
        if unknown:
            errors.append(f"{sid}: campo fora do contrato {sorted(unknown)}")
        if not skill.get("aliases") and not skill.get("deprecated_by"):
            errors.append(f"{sid}: sem aliases")
        for alias in skill.get("aliases", []):
            key = normalize(alias)
            if key in aliases:
                errors.append(f"alias repetido {alias!r}: {aliases[key]} e {sid}")
            aliases[key] = sid
    for skill in data.get("skills", []):
        if skill.get("deprecated_by") and skill["deprecated_by"] not in ids:
            errors.append(f"{skill['id']}: deprecated_by inexistente")
    return errors


# ---------------------------------------------------------------- marcação

LEVELS = ("obrigatoria", "desejavel", "citada")
# Benefícios e instruções de candidatura não descrevem requisitos.
SKIP = re.compile(
    r"beneficio|benefits|perks|o que (nos )?oferecemos|^oferecemos|vantagens|"
    r"como se candidatar|how to apply|how to refer|confirmacao|^labels"
)
DESIRED = re.compile(r"diferencia|desejave(l|is)|desired|preferred|nice to have|bonus|(?<![a-z])plus(?![a-z])|sera um|sera legal|seria (legal|otimo)")
REQUIRED = re.compile(
    r"requisit|obrigatori|must have|required|requirement|qualification|qualificac|o que (voce )?precisa|"
    r"o que (esperamos|buscamos|procuramos)|perfil que buscamos|your expertise|importante que voce|conhecimentos|experiencia necessaria|hard skills|competencias"
)


def heading(line):
    """Devolve o texto do cabeçalho se a linha abrir uma seção."""
    text = line.strip()
    match = re.match(r"^#{1,6}\s*(.+)$", text) or re.match(r"^(?:\*\*|__)(.+?)(?:\*\*|__)\s*:?$", text)
    if match:
        return match.group(1)
    if 0 < len(text) <= 60 and text.endswith(":") and not text.startswith(("-", "*", "+", "•")):
        return text
    return None


def section_level(title):
    key = normalize(title)
    if SKIP.search(key):
        return None
    if DESIRED.search(key):
        return "desejavel"
    if REQUIRED.search(key):
        return "obrigatoria"
    return "citada"


def clean(body):
    body = re.sub(r"<!--.*?-->", " ", body, flags=re.S)
    # Anúncios colados em HTML: preserva os títulos e as listas.
    body = re.sub(r"<h[1-6][^>]*>(.*?)</h[1-6]>", r"\n## \1\n", body, flags=re.S | re.I)
    body = re.sub(r"<li[^>]*>", r"\n- ", body, flags=re.I)
    body = re.sub(r"</?(?:p|br|ul|ol|div)(?![a-z0-9])[^>]*>", r"\n", body, flags=re.I)
    body = re.sub(r"</?[a-z][a-z0-9]*(?:\s[^<>]*)?/?>", " ", body, flags=re.I)
    body = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", body)
    return re.sub(r"https?://\S+|\S+@\S+\.\S+", " ", body)


def mark_text(title, body, matchers):
    """{skill_id: (nivel, trecho)} com o nível mais forte encontrado."""
    found = {}
    lines = [(title, "citada")]
    level = "citada"
    for line in clean(body).splitlines():
        opened = heading(line)
        if opened is not None:
            level = section_level(opened)
        if level is None:
            continue
        own = "desejavel" if DESIRED.search(normalize(line)) else level
        lines.append((line, own))
    for line, level in lines:
        text = normalize(line)
        hits = [(m.start(), m.end(), sid) for sid, patterns in matchers.items() for p in patterns for m in p.finditer(text)]
        for start, end, sid in hits:
            # "azure devops" não conta como "azure": vale o termo mais longo.
            if any(s <= start and end <= e and e - s > end - start for s, e, other in hits if other != sid):
                continue
            if sid not in found or LEVELS.index(level) < LEVELS.index(found[sid][0]):
                snippet = text[max(0, start - 40): end + 40]
                found[sid] = (level, snippet)
    return found


def included(issue):
    return BOARDS[issue["repo"]] == "tudo" or bool(term(INFRA_TITLE, literal=False).search(normalize(issue["title"])))


def title_key(title):
    """Todas as palavras do título, sem ordem: o cargo costuma vir entre colchetes."""
    return " ".join(sorted(set(re.findall(r"[a-z0-9+#]+", normalize(title)))))


def company(title):
    match = re.search(r"(?:\s(?:na|no)\s|@\s*)([^\[\]()|@]{2,40}?)\s*$", normalize(title))
    return match.group(1).strip(" .-") if match else ""


def apply_link(body):
    """Primeiro link externo com caminho; a página inicial de um recrutador não identifica a vaga."""
    for url in re.findall(r"https?://[^\s)>\]\"']+", body):
        if re.search(r"github\.com|githubusercontent|shields\.io|\.(png|jpe?g|gif|svg)$", url, re.I):
            continue
        link = re.sub(r"[?#].*$", "", url).rstrip("/.,").lower()
        if "/" in link.split("://", 1)[1]:
            return link
    return ""


def words(body):
    return set(re.findall(r"[a-z0-9+#]+", normalize(clean(body))))


def dedupe(issues):
    """Repostagem: mesmo título e mesma empresa ou link, em até 60 dias da primeira.

    Texto quase idêntico do mesmo autor não é descartado, só sinalizado para revisão.
    """
    firsts = []
    for issue in sorted(issues, key=lambda i: (i["created_at"], i["repo"], i["number"])):
        key, firm, link = title_key(issue["title"]), company(issue["title"]), apply_link(issue["body"])
        text, day = words(issue["body"]), dt.date.fromisoformat(issue["created_at"][:10])
        issue["repost_of"], issue["suspect_of"], issue["near_of"] = "", "", ""
        for old in firsts:
            if (day - old["day"]).days > REPOST_DAYS:
                continue
            same_author = issue["author_key"] == old["author"]
            if old["key"] == key:
                if (firm and firm == old["firm"]) or (link and link == old["link"]):
                    issue["repost_of"] = old["url"]
                    break
                if same_author:
                    issue["suspect_of"] = old["url"]
            if same_author and not issue["near_of"] and text and len(text & old["text"]) / len(text | old["text"]) >= NEAR_COPY:
                issue["near_of"] = old["url"]
        if not issue["repost_of"]:
            firsts.append({"key": key, "firm": firm, "link": link, "text": text, "day": day,
                           "url": issue["url"], "author": issue["author_key"]})


BRAZIL = r"(?<![a-z])(brasil|brazil|brasileir[ao]s?|latam|latin america|america latina|sao paulo|clt|pj)(?![a-z])"
ABROAD = r"(?<![a-z])(portugal|lisboa|mexico|argentina|colombia|chile|peru|uruguai|europe|europa|united states|usa|india)(?![a-z])"


def alerts(issue):
    text, title = normalize(issue["title"] + " " + issue["body"]), normalize(issue["title"])
    out = []
    if re.search(r"procuro|em busca de (uma )?(oportunidade|vaga|recolocacao)|disponivel para|meu curriculo|\?\s*$", title):
        out.append("pode nao ser vaga")
    if (
        not re.search(BRAZIL, text)
        or (re.search(ABROAD, title) and not re.search(BRAZIL, title))
        or re.search(r"europe only|us only|united states only|must (be )?(located|reside|live) in(?! (latam|latin america|brazil))|excluding brazil", text)
    ):
        out.append("conferir se aceita Brasil")
    if len(clean(issue["body"]).strip()) < 300:
        out.append("texto curto")
    return out


def mark(snapshot_path, skills_path, out_dir):
    out = safe_output(out_dir)
    raw = pathlib.Path(snapshot_path).read_bytes()
    taxonomy = pathlib.Path(skills_path).read_bytes().replace(b"\r\n", b"\n")
    skills = load_skills(skills_path)
    if errors := validate_skills(skills):
        sys.exit("\n".join(errors))
    matchers = {s["id"]: [term(a) for a in s["aliases"]] for s in skills["skills"] if not s.get("deprecated_by")}
    issues = [i for i in json.loads(raw)["issues"] if included(i)]
    dedupe(issues)
    rows = []
    for issue in sorted(issues, key=lambda i: (i["repo"], i["number"])):
        found = mark_text(issue["title"], issue["body"], matchers)
        flags = alerts(issue)
        if issue["repost_of"]:
            flags.append(f"repostagem de {issue['repost_of']}")
        if issue["suspect_of"] and not issue["repost_of"]:
            flags.append(f"mesmo titulo e autor de {issue['suspect_of']}")
        if issue["near_of"] and not issue["repost_of"]:
            flags.append(f"texto quase identico a {issue['near_of']}")
        rows.append({
            "url": issue["url"], "repo": issue["repo"], "created_at": issue["created_at"][:10],
            "title": issue["title"], "author_key": issue["author_key"], "repost_of": issue["repost_of"],
            "near_copy_of": issue["near_of"],
            "flags": flags,
            "skills": {sid: {"level": level, "snippet": snippet} for sid, (level, snippet) in sorted(found.items())},
        })
    result = dumps({
        "snapshot_sha256": hashlib.sha256(raw).hexdigest(),
        "skills_sha256": hashlib.sha256(taxonomy).hexdigest(),
        "vacancies": rows,
    }).encode()
    (out / "marcacao.json").write_bytes(result)
    write_review(out / "revisao-t4.csv", rows)
    print(f"{len(rows)} vagas, {sum(not r['repost_of'] for r in rows)} sem repostagem, sha256 {hashlib.sha256(result).hexdigest()[:12]}")
    return rows


def cell(text):
    """Evita que texto de terceiro seja lido como fórmula na planilha."""
    return f"'{text}" if text[:1] in ("=", "+", "-", "@") else text


def write_review(path, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        sheet = csv.writer(handle, delimiter=";")
        sheet.writerow(["n", "url", "titulo", "alertas", "obrigatorias", "desejaveis", "citadas",
                        "trechos", "incluir (s/n)", "ids errados", "ids faltando", "nivel errado (id=nivel)"])
        for number, row in enumerate(rows, 1):
            by_level = [", ".join(s for s, v in row["skills"].items() if v["level"] == level) for level in LEVELS]
            snippets = " | ".join(f"{s}: {v['snippet']}" for s, v in row["skills"].items())
            sheet.writerow([number, row["url"], cell(row["title"]), cell("; ".join(row["flags"])),
                            *by_level, cell(snippets), "", "", "", ""])


def main(argv):
    if len(argv) == 2 and argv[0] == "collect":
        collect(argv[1])
    elif len(argv) == 2 and argv[0] == "validate":
        errors = validate_skills(load_skills(argv[1]))
        print("\n".join(errors) or "taxonomia válida")
        sys.exit(1 if errors else 0)
    elif len(argv) == 4 and argv[0] == "mark":
        mark(*argv[1:])
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
