"""python -m unittest test_radar (rodar dentro desta pasta). Dados fictícios."""
import hashlib
import json
import pathlib
import tempfile
import unittest

import radar

SKILLS = {"schema_version": 1, "skills": [
    {"id": "ci-cd", "name": "CI/CD", "aliases": ["ci/cd", "integração contínua"]},
    {"id": "nodejs", "name": "Node.js", "aliases": ["node.js"]},
    {"id": "dotnet", "name": ".NET", "aliases": [".net", "c#"]},
    {"id": "java", "name": "Java", "aliases": ["java"]},
    {"id": "azure", "name": "Azure", "aliases": ["azure"]},
    {"id": "azure-devops", "name": "Azure DevOps", "aliases": ["azure devops"]},
    {"id": "terraform", "name": "Terraform", "aliases": ["terraform"]},
]}
MATCHERS = {s["id"]: [radar.term(a) for a in s["aliases"]] for s in SKILLS["skills"]}


def issue(number, title, body="", day="2026-01-01", author="a", repo="DevOps-Brasil/Vagas"):
    return {"repo": repo, "number": number, "url": f"https://x/{number}", "title": title, "body": body,
            "created_at": f"{day}T00:00:00Z", "state": "OPEN", "author_key": author, "labels": []}


def levels(body, title="Vaga"):
    return {sid: level for sid, (level, _) in radar.mark_text(title, body, MATCHERS).items()}


class Matching(unittest.TestCase):
    def test_ignora_maiusculas_e_acentos(self):
        self.assertIn("ci-cd", levels("INTEGRACAO CONTINUA"))

    def test_palavra_inteira_e_simbolos(self):
        self.assertEqual(set(levels("javascript, node.js, C# e .NET")), {"nodejs", "dotnet"})

    def test_termo_mais_longo_vence(self):
        self.assertEqual(set(levels("pipelines no Azure DevOps")), {"azure-devops"})
        self.assertEqual(set(levels("Azure DevOps e Azure")), {"azure-devops", "azure"})

    def test_ignora_urls_e_emails(self):
        self.assertEqual(levels("veja https://x.com/terraform ou terraform@x.com"), {})


class Levels(unittest.TestCase):
    def test_secoes(self):
        body = "## Requisitos\n- Terraform\n## Diferenciais\n- Java\n## Descrição\n- Azure\n## Benefícios\n- curso de CI/CD"
        self.assertEqual(levels(body), {"terraform": "obrigatoria", "java": "desejavel", "azure": "citada"})

    def test_vale_o_nivel_mais_forte(self):
        body = "**Diferenciais:**\n- Terraform\n**Requisitos obrigatórios:**\n- Terraform"
        self.assertEqual(levels(body), {"terraform": "obrigatoria"})

    def test_diferencial_na_linha(self):
        self.assertEqual(levels("## Requisitos\n- Java (diferencial)"), {"java": "desejavel"})


class Html(unittest.TestCase):
    def test_titulos_e_listas_em_html(self):
        body = "<h3>Minimum qualifications:</h3><ul><li>Java</li></ul><h3>Preferred qualifications:</h3><ul><li>Azure</li></ul><h3>Benefits</h3><p>Terraform</p>"
        self.assertEqual(levels(body), {"java": "obrigatoria", "azure": "desejavel"})


class Dedup(unittest.TestCase):
    def run_dedupe(self, *issues):
        radar.dedupe(list(issues))
        return issues

    def test_repostagem_dentro_de_60_dias(self):
        _, b, c = self.run_dedupe(
            issue(1, "[SRE] na Acme", day="2026-01-01"),
            issue(2, "[SRE] na Acme", day="2026-03-02"),
            issue(3, "[SRE] na Acme", day="2026-03-03"),
        )
        self.assertEqual(b["repost_of"], "https://x/1")
        self.assertEqual(c["repost_of"], "")

    def test_cargo_entre_colchetes_diferencia(self):
        _, b = self.run_dedupe(issue(1, "[DevOps (AWS)] Acme", "https://acme.com"),
                               issue(2, "[DevOps (Azure)] Acme", "https://acme.com"))
        self.assertEqual(b["repost_of"], "")

    def test_texto_quase_identico_so_sinaliza(self):
        body = " ".join(f"palavra{n}" for n in range(40))
        _, b = self.run_dedupe(issue(1, "Vaga A", body), issue(2, "Vaga B", body))
        self.assertEqual((b["repost_of"], b["near_of"]), ("", "https://x/1"))


class Rules(unittest.TestCase):
    def test_inclusao(self):
        self.assertTrue(radar.included(issue(1, "Dev backend")))
        self.assertFalse(radar.included(issue(2, "Dev backend", repo="backend-br/vagas")))
        self.assertTrue(radar.included(issue(3, "Dev Cloud", repo="backend-br/vagas")))

    def test_alerta_brasil(self):
        flag = "conferir se aceita Brasil"
        self.assertNotIn(flag, radar.alerts(issue(1, "SRE", "Atuamos no Brasil e em Portugal. " * 20)))
        self.assertIn(flag, radar.alerts(issue(2, "[Cidade do México] SRE", "Brazil team " * 40)))
        self.assertNotIn(flag, radar.alerts(issue(3, "SRE", "You must reside in LATAM. " * 20)))

    def test_janela_fixa_nas_duas_pontas(self):
        self.assertEqual(radar.WINDOW, ("2025-12-11", "2026-12-10"))

    def test_taxonomia(self):
        self.assertEqual(radar.validate_skills(SKILLS), [])
        bad = {"schema_version": 1, "skills": [
            {"id": "A", "name": "a", "aliases": ["x"]},
            {"id": "b", "name": "b", "aliases": ["X"], "deprecated_by": "z"},
        ]}
        self.assertEqual(len(radar.validate_skills(bad)), 3)


class Sheet(unittest.TestCase):
    def test_colunas_de_revisao(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "r.csv"
            radar.write_review(path, [{"url": "u", "title": "t", "flags": [], "skills": {}}])
            header, row = path.read_text(encoding="utf-8-sig").splitlines()
            self.assertEqual(header.split(";")[-3:], ["ids errados", "ids faltando", "nivel errado (id=nivel)"])
            self.assertEqual(len(header.split(";")), len(row.split(";")))


class EndToEnd(unittest.TestCase):
    def test_mesmas_entradas_mesmo_resultado(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = pathlib.Path(tmp)
            (tmp / "s.json").write_text(json.dumps({"issues": [issue(1, "=SRE", "## Requisitos\nTerraform")]}), encoding="utf-8")
            (tmp / "k.yaml").write_text("# comentário\n" + json.dumps(SKILLS), encoding="utf-8")
            digests = []
            for run in ("um", "dois"):
                radar.mark(tmp / "s.json", tmp / "k.yaml", tmp / run)
                digests.append(hashlib.sha256((tmp / run / "marcacao.json").read_bytes()).hexdigest())
            self.assertEqual(digests[0], digests[1])
            self.assertIn(";'=SRE;", (tmp / "um" / "revisao-t4.csv").read_text(encoding="utf-8-sig"))


if __name__ == "__main__":
    unittest.main()
