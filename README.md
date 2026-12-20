# Time de Desenvolvimento para Claude Code

Um time de software chamado por `/time-desenvolvimento`.

```
PO → Arquiteto → (UX/UI) → Desenvolvedor → Revisor → QA → PO → (DevOps)
                                ↑___________achados___|
```

| Papel | Quem | Modelo |
|---|---|---|
| PO e coordenador | a conversa principal | Sonnet |
| PO para casos complexos | subagente | Opus |
| Arquiteto, Revisor | subagentes | Opus |
| UX/UI, DevOps | subagentes | Haiku |
| Desenvolvedor, QA | subagentes | Haiku; Sonnet se o PO julgar a tarefa complexa ou após reprovação |

O comando começa em Sonnet. Isso vale para o turno em que você o chama: se a conversa continuar em novas mensagens, ela volta ao modelo da sessão, então prefira `/model sonnet` antes. Se `CLAUDE_CODE_SUBAGENT_MODEL` estiver definida, ela vence os modelos dos subagentes.

Nos pedidos complexos, o Opus define os requisitos e critérios; a coordenação e a conferência final continuam no modelo do PO principal.

## Instalar

**Opção 1 (comando exato `/time-desenvolvimento`)**

```bash
git clone https://github.com/lucasbf1992/time-desenvolvimento.git
cd time-desenvolvimento && ./install.sh
```

Não sobrescreve skills ou agentes que você já tem. Já o que ele instalou é substituído ao atualizar e apagado ao remover: se quiser editar, copie com outro nome. As descrições das skills instaladas entram em toda sessão do Claude Code (cerca de 5,5 KB). Remover: `./install.sh --remover`. Atualizar: `git pull && ./install.sh`.

**Opção 2 (plugin, dentro do Claude Code)**

```
/plugin marketplace add lucasbf1992/time-desenvolvimento
/plugin install time-desenvolvimento@time-desenvolvimento
```

Como plugin, os nomes aparecem com prefixo: `/time-desenvolvimento:time-desenvolvimento`.

Use uma opção só, para não duplicar. O repositório é privado: é preciso estar logado no GitHub com acesso a ele.

## Skills por agente e tokens

O instalador já leva as skills. Cada agente chama a que o trabalho dele pedir. Para não gastar token à toa: tarefa pequena vai sem skill, leitura só do necessário, respostas curtas e nenhum agente cria outros agentes.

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
