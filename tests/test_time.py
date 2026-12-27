#!/usr/bin/env python3
"""Testes do red_check.py, do hook commit-msg e do instalador. Rode: python3 tests/test_time.py"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(RAIZ, "skills", "time-desenvolvimento", "scripts")
TEM_PYTEST = subprocess.run([sys.executable, "-c", "import pytest"], capture_output=True).returncode == 0


def rodar(*cmd, cwd=None, env=None):
    r = subprocess.run(cmd, cwd=cwd, text=True, capture_output=True, env={**os.environ, **(env or {})})
    return r.returncode, r.stdout + r.stderr


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = self._tmp.name
        self.addCleanup(self._tmp.cleanup)

    def escrever(self, caminho, texto):
        destino = os.path.join(self.dir, caminho)
        os.makedirs(os.path.dirname(destino), exist_ok=True)
        with open(destino, "w", encoding="utf-8") as f:
            f.write(texto)
        return destino

    def git(self, *args):
        codigo, saida = rodar("git", "-c", "user.name=t", "-c", "user.email=t@t", *args, cwd=self.dir)
        self.assertEqual(codigo, 0, saida)


@unittest.skipUnless(TEM_PYTEST, "precisa do pytest")
class RedCheck(Base):
    ANTIGO = "from loja import total\n\ndef test_um():\n    assert total(5, 1) == 5\n"

    def setUp(self):
        super().setUp()
        self.git("init", "-q", "-b", "main")
        self.escrever("loja.py", "def total(preco, qtd):\n    return preco\n")
        self.escrever("tests/test_loja.py", self.ANTIGO)
        self.git("add", "-A")
        self.git("commit", "-qm", "base")
        self.git("switch", "-qc", "correcao")
        self.escrever("loja.py", "def total(preco, qtd):\n    return preco * qtd\n\ndef frete():\n    return 7\n")

    def conferir(self, *args, env=None):
        codigo, saida = rodar(sys.executable, os.path.join(SCRIPTS, "red_check.py"),
                              "--python", sys.executable, *args, cwd=self.dir, env=env)
        _, copias = rodar("git", "worktree", "list", cwd=self.dir)
        self.assertEqual(len(copias.strip().splitlines()), 1, "sobrou cópia temporária")
        return codigo, saida

    def test_falha_na_assercao_e_aprovada(self):
        self.escrever("tests/test_loja.py", self.ANTIGO + "\ndef test_dois():\n    assert total(5, 2) == 10\n")
        codigo, saida = self.conferir()
        self.assertEqual(codigo, 0, saida)
        self.assertIn("test_dois: falha na asserção", saida)
        self.assertNotIn("test_um", saida)

    def test_funcao_nova_e_aprovada_com_aviso(self):
        self.escrever("tests/test_frete.py", "from loja import frete\n\ndef test_frete():\n    assert frete() == 7\n")
        codigo, saida = self.conferir()
        self.assertEqual(codigo, 0, saida)
        self.assertIn("aviso: falha porque frete", saida)

    def test_teste_que_ja_passava_e_recusado_salvo_justificativa(self):
        self.escrever("tests/test_loja.py", self.ANTIGO + "\ndef test_fraco():\n    assert total(3, 1) == 3\n")
        self.assertEqual(self.conferir()[0], 1)
        self.assertEqual(self.conferir("--justificar", "test_fraco=protege o caso de uma unidade")[0], 0)
        self.assertEqual(self.conferir("--justificar", "test_fraco=ok")[0], 3)

    def test_outro_erro_e_inconclusivo(self):
        self.escrever("tests/test_outro.py", "import loja\n\ndef test_outro():\n"
                      "    if loja.total(5, 2) != 10:\n        raise RuntimeError('sem conexão')\n")
        codigo, saida = self.conferir()
        self.assertEqual(codigo, 2, saida)
        self.assertIn("INCONCLUSIVO: 1", saida)

    def test_codigo_sem_teste_e_recusado(self):
        self.assertEqual(self.conferir()[0], 1)
        self.assertEqual(self.conferir("--sem-teste", "refatoração sem mudança")[0], 0)

    def test_teste_que_falha_no_codigo_atual_e_recusado(self):
        self.escrever("tests/test_ruim.py", "def test_ruim():\n    assert False\n")
        self.assertEqual(self.conferir()[0], 1)

    def test_pacote_apontado_para_o_codigo_novo_nao_engana(self):
        self.escrever("tests/test_loja.py", self.ANTIGO + "\ndef test_dois():\n    assert total(5, 2) == 10\n")
        codigo, saida = self.conferir(env={"PYTHONPATH": self.dir})
        self.assertEqual(codigo, 0, saida)

    def test_teste_antigo_removido_e_recusado_salvo_justificativa(self):
        novo = "from loja import total\n\ndef test_dois():\n    assert total(5, 2) == 10\n"
        self.escrever("tests/test_loja.py", novo)
        codigo, saida = self.conferir()
        self.assertEqual(codigo, 1, saida)
        self.assertIn("test_um: teste antigo removido", saida)
        self.assertEqual(self.conferir("--justificar", "test_um=coberto por test_dois agora")[0], 0)

    def test_arquivo_de_teste_apagado_e_recusado(self):
        os.remove(os.path.join(self.dir, "tests/test_loja.py"))
        self.escrever("tests/test_frete.py", "from loja import frete\n\ndef test_frete():\n    assert frete() == 7\n")
        self.assertEqual(self.conferir()[0], 1)

    def test_teste_movido_de_arquivo_e_aceito(self):
        os.remove(os.path.join(self.dir, "tests/test_loja.py"))
        self.escrever("tests/test_total.py", self.ANTIGO + "\ndef test_dois():\n    assert total(5, 2) == 10\n")
        codigo, saida = self.conferir("--justificar", "test_um=só mudou de arquivo")
        self.assertEqual(codigo, 0, saida)
        self.assertNotIn("removido", saida)

    def test_teste_antigo_com_outro_resultado_gera_aviso(self):
        self.escrever("loja.py", "def total(preco, qtd):\n    return 0\n")
        self.escrever("tests/test_loja.py", self.ANTIGO.replace("== 5", "== 0"))
        codigo, saida = self.conferir()
        self.assertEqual(codigo, 0, saida)
        self.assertIn("aviso: teste antigo passou a esperar outro resultado", saida)

    def test_sem_mudanca_para_comparar_nao_aprova(self):
        self.git("checkout", "-q", "--", ".")
        self.assertEqual(self.conferir()[0], 3)

    def test_na_principal_compara_com_o_remoto(self):
        self.git("switch", "-q", "main")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.git("commit", "-qam", "sem teste")
        self.assertEqual(self.conferir()[0], 1)

    def test_projeto_em_subpasta(self):
        self.git("checkout", "-q", "--", ".")
        self.escrever("api/preco.py", "def dobro(n):\n    return n\n")
        self.escrever("api/tests/test_preco.py", "from preco import dobro\n\ndef test_zero():\n    assert dobro(0) == 0\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "api")
        self.escrever("api/preco.py", "def dobro(n):\n    return n * 2\n")
        self.escrever("api/tests/test_preco.py", "from preco import dobro\n\ndef test_zero():\n    assert dobro(0) == 0\n\n"
                      "def test_dois():\n    assert dobro(2) == 4\n")
        codigo, saida = self.conferir("--projeto", "api", "--base", "HEAD")
        self.assertEqual(codigo, 0, saida)


class Hook(Base):
    def conferir(self, mensagem):
        arquivo = self.escrever("MSG", mensagem)
        return rodar("bash", os.path.join(SCRIPTS, "commit-msg"), arquivo)[0]

    def test_recusa_dados_do_modelo(self):
        for linha in ("Co-Authored-By: Claude <noreply@anthropic.com>",
                      "Co-Authored-By: Claude Opus 5.6 <x@y.z>",
                      "Co-authored-by: OpenBot <335604065+openbotgit[bot]@users.noreply.github.com>",
                      "Co-authored-by: Cursor <cursoragent@cursor.com>",
                      "🤖 Generated with [Claude Code](https://claude.com/claude-code)",
                      "Claude-Session: https://claude.ai/code/session_1",
                      "Gerado com Claude", "Made-with: Cursor", "Generated by Claude Code",
                      "Co-authored-by: Aider (gpt-5) <a@b>", "Signed-off-by: Claude <noreply@anthropic.com>",
                      "Modelo: claude-opus-5-6"):
            self.assertEqual(self.conferir(f"feat: login\n\n{linha}\n"), 1, linha)

    def test_aceita_mensagem_normal_e_coautor_humano(self):
        for texto in ("feat: login\n\nCo-authored-by: Ana Lima <ana@empresa.com>\n",
                      "feat: login\n\nCo-authored-by: Claude Dupont <claude@empresa.fr>\n",
                      "feat: integra a API do Claude no chat\n", "fix: cursor do editor some ao salvar\n",
                      "model: ajusta o relacionamento de Pedido\n", "feat: relatório gerado por gemini via API\n",
                      "fix: lista\n\ncriado com cursor do banco\n", "docs: explica o claude.ai/code no guia\n",
                      "fix: total\n# Co-Authored-By: Claude <noreply@anthropic.com>\n"):
            self.assertEqual(self.conferir(texto), 0, texto)


class Instalador(Base):
    def instalar(self, *args):
        return rodar("bash", os.path.join(RAIZ, "install.sh"), *args, env={"CLAUDE_CONFIG_DIR": self.dir})

    def test_instala_avisa_diferenca_e_preserva_configuracao(self):
        self.escrever("settings.json", '{"model": "opus", "attribution": {"outra": 1}}')
        self.escrever("skills/grilling/SKILL.md", "minha versão\n")
        codigo, saida = self.instalar()
        self.assertEqual(codigo, 0, saida)
        self.assertIn("DIFERENTE): skills/grilling", saida)
        with open(os.path.join(self.dir, "settings.json"), encoding="utf-8") as f:
            config = json.load(f)
        self.assertEqual(config, {"model": "opus", "attribution": {"outra": 1, "commit": "", "pr": "", "sessionUrl": False}})
        self.assertTrue(os.path.exists(os.path.join(self.dir, "skills/time-desenvolvimento/scripts/red_check.py")))
        self.assertEqual(self.instalar()[0], 0)
        self.assertEqual(self.instalar("--remover")[0], 0)
        self.assertTrue(os.path.exists(os.path.join(self.dir, "skills/grilling/SKILL.md")))
        self.assertFalse(os.path.exists(os.path.join(self.dir, "skills/time-desenvolvimento")))

    def test_configuracao_invalida_nao_e_tocada(self):
        self.escrever("settings.json", "{quebrado")
        codigo, saida = self.instalar()
        self.assertEqual(codigo, 0, saida)
        self.assertIn("não mexi nele", saida)
        with open(os.path.join(self.dir, "settings.json"), encoding="utf-8") as f:
            self.assertEqual(f.read(), "{quebrado")

    def test_hook_no_projeto(self):
        self.git("init", "-q")
        self.assertEqual(self.instalar("--hook", self.dir)[0], 0)
        self.assertEqual(self.instalar("--hook", self.dir)[0], 0)
        recusado = rodar("git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "--allow-empty", "-m",
                         "x\n\nCo-Authored-By: Claude <noreply@anthropic.com>", cwd=self.dir)
        self.assertNotEqual(recusado[0], 0)
        self.git("commit", "--allow-empty", "-m", "x")
        self.escrever(".git/hooks/commit-msg", "#!/bin/sh\nexit 0\n")
        self.assertEqual(self.instalar("--hook", self.dir)[0], 1)


if __name__ == "__main__":
    unittest.main()
