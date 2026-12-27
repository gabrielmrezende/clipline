<!-- English is fine. Code, comments and commit messages are in Portuguese. -->

## O que muda / What changes

## Como testei / How I tested

- [ ] `ruff check esteira tests scripts .claude/hooks`
- [ ] `python -m pytest -n 4`
- [ ] `npm test` e `npx tsc -b` em `painel-web/` (se mexeu no painel / if the panel changed)
- [ ] `npm run e2e` (se mexeu no painel / if the panel changed)
- [ ] Assisti a um corte feito com a mudança (se mexeu no vídeo) / I watched a clip made with this change (if it changes the video)

## Cuidados / Care

- [ ] Nada publica, gasta ou sobrescreve sem confirmação humana. / Nothing is published, paid for or overwritten without a person's yes.
- [ ] Sem vídeos, músicas, modelos, chaves ou dados do canal no commit. / No videos, music, models, keys or channel data in the commit.
- [ ] Código de outro projeto só com licença que permite, e com o crédito em `THIRD_PARTY_NOTICES.md`. / Code from elsewhere only under a licence that allows it, credited in `THIRD_PARTY_NOTICES.md`.
- [ ] Mudou um padrão? Um canal já configurado continua funcionando, e o `CHANGELOG.md` conta. / Changed a default? Existing channels keep working and `CHANGELOG.md` says so.
