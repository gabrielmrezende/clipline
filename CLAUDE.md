# clipline: Claude Code

As regras comuns aos agentes estão no `AGENTS.md`:

@AGENTS.md

## Só no Claude Code

- As pastas irmãs entram pelo `additionalDirectories` de `.claude/settings.json`.
- As travas rodam pela cópia `.claude/hooks/travas.py`, que só o dono atualiza (`travas/LEIA.md`).
- Para escrever os `post.md` fora do `fazer`, um subagente por corte, em paralelo.
- Comandos: `/episodio` (do link aos cortes), `/corrigir-corte` e `/agendar`.
