#!/usr/bin/env python3
"""Confere se cada teste novo falha no código antigo e passa no código atual.

Uso, na raiz do projeto (onde fica o composer.json ou o pyproject.toml):
  python3 red_check.py
  python3 red_check.py --justificar "nome do teste=por que ele já passava antes"
  python3 red_check.py --sem-teste "refatoração sem mudança de comportamento"
  python3 red_check.py --prefixo "docker compose exec -T -w /var/www/html/{dir} app"

O código antigo é o ponto em que a branch saiu da principal; na própria principal, o que já foi
enviado ao remoto ou, sem remoto, o último commit. Mudanças ainda sem commit também contam.
Teste antigo removido também precisa de --justificar. Aceita PHPUnit, Pest e pytest.

Saída: 0 aprovado | 1 recusado | 2 inconclusivo | 3 ambiente ou uso incorreto
"""
import argparse
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

APROVADO, RECUSADO, INCONCLUSIVO, AMBIENTE = 0, 1, 2, 3
XML = ".red-check.xml"
COPIAR = ["vendor", ".env", ".env.testing", "public/build"]

# Erros de algo que ainda não existe. O nome capturado precisa aparecer na mudança.
AUSENTE = [
    r'(?:Class|Interface|Trait|Enum) "([^"]+)" not found',
    r"Target class \[([^\]]+)\] does not exist",
    r"Call to undefined (?:method|function) ([\w\\:]+)",
    r"Undefined (?:constant|property:?|array key|variable) \"?\$?([\w\\:$]+)",
    r"Unknown named parameter \$(\w+)",
    r"Route \[([^\]]+)\] not defined",
    r"View \[([^\]]+)\] not found",
    r'(?:Command|command) "([^"]+)" (?:is not defined|does not exist)',
    r"include\(([^)]+)\): Failed to open stream",
    r"no such (?:table|column): ([\w.]+)",
    r"has no column named (\w+)",
    r"(?:relation|column) \"([\w.]+)\" (?:of relation \"\w+\" )?does not exist",
    r"Table '([\w.]+)' doesn't exist",
    r"Unknown column '([\w.]+)'",
    r"cannot import name '(\w+)'",
    r"No module named '([\w.]+)'",
    r"has no attribute '(\w+)'",
    r"name '(\w+)' is not defined",
    r"unexpected keyword argument '(\w+)'",
    r"fixture '(\w+)' not found",
]


class ErroDeAmbiente(Exception):
    pass


def git(*args, cwd, ok=True):
    r = subprocess.run(["git", "-c", "core.quotepath=off", *args], cwd=cwd, text=True,
                       errors="replace", capture_output=True)
    if ok and r.returncode:
        raise ErroDeAmbiente(f"git {args[0]}: {r.stderr.strip()}")
    return r.stdout if r.returncode == 0 else ""


def achar_base(raiz, pedida):
    if pedida:
        return git("rev-parse", "--verify", pedida + "^{commit}", cwd=raiz).strip()
    head = git("rev-parse", "HEAD", cwd=raiz).strip()
    atual = git("branch", "--show-current", cwd=raiz, ok=False).strip()
    remota = git("symbolic-ref", "--short", "refs/remotes/origin/HEAD", cwd=raiz, ok=False).strip()
    locais = [n for n in ("main", "master") if n != atual]
    for nome in filter(None, [remota, *locais, "origin/main", "origin/master"]):
        base = git("merge-base", "HEAD", nome, cwd=raiz, ok=False).strip()
        if base:
            return base
    return head


def eh_teste(caminho):
    nome = os.path.basename(caminho)
    if nome.endswith(".py"):
        return nome.startswith("test_") or nome.endswith("_test.py")
    return nome.endswith("Test.php")


def eh_apoio(caminho):
    """Arquivos que os testes usam: helpers, fixtures, conftest."""
    partes = caminho.split("/")
    return "tests" in partes[:-1] or "test" in partes[:-1] or partes[-1] == "conftest.py"


def mudancas(raiz, sub, base, filtro="AMT"):
    """Arquivos alterados desde a base, relativos ao projeto, incluindo os sem commit."""
    alterados = git("diff", "--no-renames", "--name-only", f"--diff-filter={filtro}", "-z", base, "--", ".",
                    cwd=os.path.join(raiz, sub)).split("\0")
    if filtro == "D":
        prefixo = "" if sub in ("", ".") else sub + "/"
        return sorted(c[len(prefixo):] for c in alterados if c)
    novos = git("ls-files", "--others", "--exclude-standard", "--full-name", "-z",
                cwd=os.path.join(raiz, sub)).split("\0")
    prefixo = "" if sub in ("", ".") else sub + "/"
    return sorted({c[len(prefixo):] for c in alterados + novos if c})


def texto_da_mudanca(raiz, sub, base, arquivos):
    """Caminhos e linhas novas do código, sem os testes: é o que a mudança cria."""
    projeto = os.path.join(raiz, sub)
    codigo = [a for a in arquivos if not eh_teste(a) and not eh_apoio(a)]
    partes = list(codigo)
    for a in codigo:
        diff = git("diff", "-U0", base, "--", a, cwd=projeto)
        if diff:
            partes += [l[1:] for l in diff.splitlines() if l.startswith("+") and not l.startswith("+++")]
        else:
            try:
                with open(os.path.join(projeto, a), encoding="utf-8", errors="replace") as f:
                    partes.append(f.read(200_000))
            except OSError:
                pass
    return codigo, "\n".join(partes)


def python_do_projeto(projeto):
    for venv in (".venv", "venv"):
        p = os.path.join(projeto, venv, "bin", "python")
        if os.path.exists(p):
            return p
    ativo = os.environ.get("VIRTUAL_ENV")
    if ativo and os.path.exists(os.path.join(ativo, "bin", "python")):
        return os.path.join(ativo, "bin", "python")
    return "python3"


def rodar(teste, pasta, projeto, args):
    """Roda um arquivo de teste. Devolve ({nome: (estado, mensagem)}, saída)."""
    xml = os.path.join(pasta, XML)
    if os.path.exists(xml):
        os.remove(xml)
    if teste.endswith(".py"):
        cmd = [args.python or ("python3" if args.prefixo else python_do_projeto(projeto)),
               "-m", "pytest", "-q", "-p", "no:cacheprovider", f"--junitxml={XML}", teste]
    else:
        pest = os.path.exists(os.path.join(pasta, "vendor", "bin", "pest"))
        cmd = ["php", "vendor/bin/" + ("pest" if pest else "phpunit"), f"--log-junit={XML}", teste]
    ambiente = dict(os.environ)
    if args.prefixo:
        rel = os.path.relpath(pasta, projeto)
        cmd = shlex.split(args.prefixo.replace("{dir}", rel)) + cmd
    else:
        # Sem isto, um pacote instalado com "pip install -e" traria o código novo para a cópia.
        caminhos = [pasta, os.path.join(pasta, "src"), ambiente.get("PYTHONPATH", "")]
        ambiente["PYTHONPATH"] = os.pathsep.join(c for c in caminhos if c)
        ambiente["PYTHONDONTWRITEBYTECODE"] = "1"
    try:
        r = subprocess.run(cmd, cwd=projeto if args.prefixo else pasta, env=ambiente, text=True,
                           errors="replace", capture_output=True, timeout=args.tempo)
        saida = r.stdout + r.stderr
    except FileNotFoundError as e:
        raise ErroDeAmbiente(f"comando não encontrado: {e.filename}")
    except subprocess.TimeoutExpired:
        return {}, f"passou de {args.tempo}s sem terminar"
    resultados = {}
    try:
        for caso in ET.parse(xml).getroot().iter("testcase"):
            chave = (caso.get("classname") or "", caso.get("name") or "")
            falha, erro, pulado = caso.find("failure"), caso.find("error"), caso.find("skipped")
            no = falha if falha is not None else erro
            if no is not None:
                msg = f"{no.get('message') or ''}\n{no.text or ''}".strip()
                resultados[chave] = ("falha" if falha is not None else "erro", msg)
            else:
                resultados[chave] = ("pulado" if pulado is not None else "passou", "")
    except (OSError, ET.ParseError):
        pass
    finally:
        if os.path.exists(xml):
            try:
                os.remove(xml)
            except OSError:
                pass
    return resultados, saida


def eh_assercao(teste, estado, msg):
    if estado != "falha":
        return False
    if teste.endswith(".py"):
        # O pytest chama de "failure" qualquer exceção dentro do teste.
        return bool(re.match(r"(AssertionError|assert\b|Failed:)", msg))
    return True


def ausente_na_mudanca(msg, novo):
    for padrao in AUSENTE:
        for nome in re.findall(padrao, msg):
            curto = [p for p in re.split(r"[\\/:.\s$]+", nome) if p and p != "php"]
            if curto and re.search(rf"(?<!\w){re.escape(curto[-1])}(?!\w)", novo):
                return nome
    return None


def classificar(teste, estado, msg, novo):
    if eh_assercao(teste, estado, msg):
        return "ok", "falha na asserção"
    if estado in ("falha", "erro"):
        nome = ausente_na_mudanca(msg, novo)
        if nome:
            return "ok", f"aviso: falha porque {nome} ainda não existia"
        # O PHPUnit repete o nome do teste na primeira linha.
        linhas = [l for l in msg.splitlines() if l.strip() and not re.fullmatch(r"[\w\\]+::\w+.*", l.strip())]
        return "inconclusivo", "outro erro no código antigo: " + (linhas[0][:160] if linhas else "sem mensagem")
    if estado == "pulado":
        return "inconclusivo", "foi pulado no código antigo"
    return "recusado", "já passava no código antigo"


def sem_dados(nome):
    """Nome do teste sem o conjunto de dados: test_x[1] e "x with data set #0" viram só o teste."""
    return re.sub(r"(\[.*\]| with (data set|\().*)$", "", nome, flags=re.S)


def copiar_dependencias(projeto, copia, extras):
    for item in COPIAR + extras:
        origem, destino = os.path.join(projeto, item), os.path.join(copia, item)
        if not os.path.exists(origem) or os.path.exists(destino):
            continue
        os.makedirs(os.path.dirname(destino), exist_ok=True)
        # Cópia real: com link simbólico, o autoload do Composer carregaria o código novo.
        if os.path.isdir(origem):
            if subprocess.run(["cp", "-a", origem, destino], capture_output=True).returncode:
                shutil.copytree(origem, destino, symlinks=True, dirs_exist_ok=True)
        else:
            shutil.copy2(origem, destino)


def conferir_ambiente(testes, copia, projeto, args):
    """Os testes antigos precisam rodar na cópia; senão, o vermelho não prova nada."""
    antigos = [t for t in testes if os.path.exists(os.path.join(copia, t))]
    for extensao in {os.path.splitext(t)[1] for t in testes}:
        if any(t.endswith(extensao) for t in antigos):
            continue
        achados = []
        for pasta, dirs, nomes in os.walk(copia):
            dirs[:] = sorted(d for d in dirs if d not in ("vendor", "node_modules", ".venv", "venv", ".git"))
            achados += [os.path.relpath(os.path.join(pasta, n), copia) for n in sorted(nomes)
                        if n.endswith(extensao) and eh_teste(n)]
        antigos += achados[:3]
    anteriores, saida, passou = {}, "", {}
    for t in antigos:
        resultado, saida = rodar(t, copia, projeto, args)
        anteriores[t] = resultado
        ext = os.path.splitext(t)[1]
        passou[ext] = passou.get(ext, False) or any(e == "passou" for e, _ in resultado.values())
    for ext, ok in passou.items():
        if not ok:
            raise ErroDeAmbiente("nenhum teste antigo passou na cópia do código antigo.\n"
                                 + "\n".join(saida.strip().splitlines()[-15:]))
    return anteriores


def conferir(args):
    projeto = os.path.realpath(args.projeto)
    raiz = os.path.realpath(git("rev-parse", "--show-toplevel", cwd=projeto).strip())
    sub = os.path.relpath(projeto, raiz)
    base = achar_base(raiz, args.base)
    arquivos = mudancas(raiz, sub, base)
    testes = [a for a in arquivos if eh_teste(a)]
    apagados = mudancas(raiz, sub, base, "D")
    testes_apagados = [a for a in apagados if eh_teste(a)]
    if not arquivos and not apagados:
        raise ErroDeAmbiente(f"nenhuma mudança desde {base[:8]}; informe o código antigo com --base")
    codigo, novo = texto_da_mudanca(raiz, sub, base, arquivos)
    print(f"Base {base[:8]} | {len(testes)} arquivo(s) de teste alterado(s)")

    if not testes and not testes_apagados:
        if not any(a.endswith((".php", ".py")) for a in codigo + apagados):
            print("APROVADO: não há mudança de código PHP ou Python.")
            return APROVADO
        if args.sem_teste:
            print(f"APROVADO COM JUSTIFICATIVA: sem teste novo. Motivo: {args.sem_teste}")
            return APROVADO
        print("RECUSADO: há mudança de código sem teste novo ou alterado.")
        return RECUSADO

    justificativas = []
    for j in args.justificar:
        nome, _, motivo = j.partition("=")
        if not nome.strip() or len(motivo.strip()) < 10:
            raise ErroDeAmbiente('use --justificar "nome do teste=motivo", com um motivo de verdade')
        justificativas.append((nome.strip(), motivo.strip()))

    atuais = {}
    for t in testes:
        atuais[t], saida = rodar(t, projeto, projeto, args)
        if not atuais[t]:
            raise ErroDeAmbiente(f"{t} não rodou no código atual.\n"
                                 + "\n".join(saida.strip().splitlines()[-15:]))
        ruins = [n for n, (e, _) in atuais[t].items() if e in ("falha", "erro")]
        if ruins:
            print(f"RECUSADO: {t} não passa no código atual.")
            print("\n".join(f"  - {n[1]}" for n in ruins[:10]))
            return RECUSADO

    # Com prefixo (Docker), a cópia precisa ficar dentro do projeto para o container enxergar.
    pai = tempfile.mkdtemp(prefix=".red-check-" if args.prefixo else "red-check-",
                           dir=projeto if args.prefixo else None)
    arvore = os.path.join(pai, "c")
    contagem = {"ok": 0, "recusado": 0, "inconclusivo": 0}
    try:
        git("-c", "core.hooksPath=/dev/null", "worktree", "add", "-q", "--detach", arvore, base, cwd=raiz)
        copia = os.path.normpath(os.path.join(arvore, sub))
        if not os.path.isdir(copia):
            raise ErroDeAmbiente("o projeto não existia no código antigo; não há com o que comparar")
        copiar_dependencias(projeto, copia, args.copiar)
        anteriores = conferir_ambiente(testes + testes_apagados, copia, projeto, args)
        presentes = {sem_dados(n) for casos in atuais.values() for _, n in casos}
        for t in testes + testes_apagados:
            for nome in sorted({sem_dados(n) for _, n in anteriores.get(t, {})} - presentes):
                dado = next((m for n, m in justificativas if n in nome), None)
                veredito = "ok" if dado else "recusado"
                contagem[veredito] += 1
                print(f"  [{veredito}] {t} > {nome}: " + (f"justificado: {dado}" if dado else "teste antigo removido"))
        for a in arquivos:
            if eh_teste(a) or eh_apoio(a):
                os.makedirs(os.path.dirname(os.path.join(copia, a)), exist_ok=True)
                shutil.copy2(os.path.join(projeto, a), os.path.join(copia, a))
        for t in testes:
            antes, saida = rodar(t, copia, projeto, args)
            for chave, (estado_atual, _) in atuais[t].items():
                existia = chave in anteriores.get(t, {})
                if chave in antes:
                    estado, msg = antes[chave]
                else:
                    # O arquivo nem carregou: vale o erro que o impediu.
                    estado, msg = "erro", "\n".join(m for _, m in antes.values() if m) or saida
                if existia and estado == "passou":
                    continue  # teste antigo que segue passando nos dois lados
                if estado_atual == "pulado":
                    veredito, motivo = "recusado", "é pulado no código atual, então não prova nada"
                else:
                    veredito, motivo = classificar(t, estado, msg, novo)
                    if veredito == "ok" and existia and anteriores[t][chave][0] == "passou":
                        motivo = "aviso: teste antigo passou a esperar outro resultado"
                if veredito == "recusado":
                    dado = next((m for n, m in justificativas if n in chave[1]), None)
                    if dado:
                        veredito, motivo = "ok", f"justificado: {dado}"
                contagem[veredito] += 1
                print(f"  [{veredito}] {t} > {chave[1]}: {motivo}")
    finally:
        git("worktree", "remove", "--force", arvore, cwd=raiz, ok=False)
        shutil.rmtree(pai, ignore_errors=True)
        git("worktree", "prune", cwd=raiz, ok=False)
        if os.path.exists(pai):
            print(f"aviso: apague a pasta temporária {pai} (arquivos criados por outro usuário)")

    if contagem["recusado"]:
        print(f"RECUSADO: {contagem['recusado']} teste(s) sem prova. Corrija o teste ou use --justificar.")
        return RECUSADO
    if contagem["inconclusivo"]:
        print(f"INCONCLUSIVO: {contagem['inconclusivo']} teste(s) para o Revisor analisar.")
        return INCONCLUSIVO
    if not contagem["ok"]:
        if args.sem_teste:
            print(f"APROVADO COM JUSTIFICATIVA: nenhum teste prova a mudança. Motivo: {args.sem_teste}")
            return APROVADO
        print("RECUSADO: os testes alterados já passavam antes; nenhum prova a mudança.")
        return RECUSADO
    print(f"APROVADO: {contagem['ok']} teste(s) conferido(s).")
    return APROVADO


def main():
    p = argparse.ArgumentParser(description="Confere se os testes novos falham no código antigo.")
    p.add_argument("--projeto", default=".", help="pasta do projeto (padrão: a atual)")
    p.add_argument("--base", help="commit ou branch do código antigo")
    p.add_argument("--justificar", action="append", default=[], metavar="TESTE=MOTIVO")
    p.add_argument("--sem-teste", metavar="MOTIVO", help="mudança que não pede teste novo")
    p.add_argument("--prefixo", help="comando do container; {dir} vira a pasta a usar")
    p.add_argument("--python", help="interpretador a usar com o pytest")
    p.add_argument("--copiar", action="append", default=[], help="arquivo ignorado pelo Git de que os testes precisam")
    p.add_argument("--tempo", type=int, default=600, help="limite em segundos por arquivo")
    args = p.parse_args()
    try:
        return conferir(args)
    except ErroDeAmbiente as e:
        print(f"AMBIENTE: {e}")
        return AMBIENTE


if __name__ == "__main__":
    sys.exit(main())
