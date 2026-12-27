# Time de Desenvolvimento para Claude Code

Um time de software chamado por `/time-desenvolvimento`.

```
PO → Arquiteto → (UX/UI) → Desenvolvedor → portão → Revisor → QA → PO → (DevOps)
                                ↑_____uma correção, só bloqueantes_____|
```

| Papel | Quem | Modelo |
|---|---|---|
| PO e coordenador | a conversa principal | Sonnet |
| PO para casos complexos | subagente | Opus |
| Arquiteto, Revisor | subagentes | Opus |
| UX/UI, DevOps | subagentes | Haiku |
| Desenvolvedor | subagente | Sonnet; Haiku em ajuste trivial; Opus em correção difícil |
| QA | subagente | Haiku; Sonnet se a tarefa for complexa |

O comando começa em Sonnet. Isso vale para o turno em que você o chama: se a conversa continuar em novas mensagens, ela volta ao modelo da sessão, então prefira `/model sonnet` antes. O modelo definido em cada agente vale mais que a variável `CLAUDE_CODE_SUBAGENT_MODEL`.

Nos pedidos complexos, o Opus define os requisitos e critérios; a coordenação e a conferência final continuam no modelo do PO principal.

## Instalar em um computador novo

**1. Confira o que é preciso**

- [Claude Code](https://code.claude.com/docs) instalado e com login feito
- Git e Python 3 (`git --version` e `python3 --version`)
- Linux ou macOS; no Windows, use o WSL
- Acesso a este repositório, que é privado. Com o [GitHub CLI](https://cli.github.com), entre com `gh auth login` e aceite usar o login também no Git

**2. Baixe e instale**

```bash
git clone https://github.com/lucasbf1992/time-desenvolvimento.git
cd time-desenvolvimento
./install.sh
```

O instalador copia agentes e skills para `~/.claude` e desliga a assinatura do modelo nos commits. As skills já vêm junto: não é preciso instalar mais nada.

**3. Leia os avisos**

Ele não sobrescreve o que você já tem. Se aparecer `DIFERENTE` ao lado de um item, o Claude Code vai usar a sua versão, e não a testada com o time. Para usar a do time, mova a sua para outro lugar e rode `./install.sh` de novo.

**4. Proteja os commits de cada projeto**

O Git não leva hooks no clone, então repita isto em cada projeto e em cada computador:

```bash
./install.sh --hook /caminho/do/projeto
```

**5. Teste**

Abra uma sessão nova do Claude Code em um projeto e digite `/time-desenvolvimento`. Sem pedido, ele pergunta o que você quer construir.

### Atualizar e remover

```bash
git pull && ./install.sh     # atualizar
./install.sh --remover       # remover
```

O que o time instalou é substituído ao atualizar e apagado ao remover: se quiser editar, copie com outro nome. Depois de atualizar, repita o `--hook` nos projetos para levar a versão nova do hook. As descrições das skills entram em toda sessão do Claude Code (cerca de 5,5 KB).

### Alternativa: como plugin

Dentro do Claude Code:

```
/plugin marketplace add lucasbf1992/time-desenvolvimento
/plugin install time-desenvolvimento@time-desenvolvimento
```

Os nomes ganham prefixo: `/time-desenvolvimento:time-desenvolvimento`. Use uma opção só, para não duplicar.

## Commits sem dados do modelo

O instalador desliga a assinatura do Claude Code em commits e PRs (chave `attribution` do `settings.json`; o arquivo anterior fica em `settings.json.antes-do-time`). Para recusar também o que vier de outra ferramenta, instale o hook em cada projeto:

```bash
./install.sh --hook /caminho/do/projeto
```

Ele bloqueia assinaturas de IA, coautores que sejam agentes e links de sessão. Coautores humanos passam, e um hook `commit-msg` que já exista é mantido. Na opção plugin, faça as duas coisas por este script.

## Portão antes da revisão

O `red_check.py` recusa a entrega quando um teste novo já passava no código antigo, porque ele não prova a mudança. Também recusa teste antigo removido sem justificativa. Aceita PHPUnit, Pest e pytest. Ele cria uma cópia temporária do código antigo, com `vendor/` e `.env`, e a apaga no fim: os testes rodam no banco que o seu `.env` ou `phpunit.xml` definir, então use um banco só de testes.

Para testar os scripts deste repositório: `python3 tests/test_time.py`.

## Skills por agente e tokens

O instalador já leva as skills. Cada agente chama a que o trabalho dele pedir. As skills ficam copiadas neste repositório, então a versão só muda quando uma nova for testada e trazida para cá. Para não gastar token à toa: há uma única correção por entrega, tarefa pequena vai sem skill, leitura só do necessário, respostas curtas e nenhum agente cria outros agentes.

## Usar

O Claude Code vai pedir permissão para rodar comandos (testes, por exemplo). Sem ela o time não testa a entrega e avisa isso.

```
/time-desenvolvimento criar uma API de tarefas com login
/grill-me
```

## Skills incluídas

- `tlc-*` (8): Tech Leads Club e autores citados em cada `SKILL.md`.
- `grill-me`, `grilling`, `grill-with-docs`, `domain-modeling`: Matt Pocock.

Créditos e licenças em [CREDITOS.md](CREDITOS.md). Algumas skills `tlc` usam scripts em Python 3.
