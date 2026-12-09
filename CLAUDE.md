profile: research-code
status: active
standards: ~/Documents/standards/STANDARDS.md

@AGENTS.md
@geospatial-practices.md

## Claude Code

- Kit chain for code work: brainstorming, writing-plans, build-flow, verify, finish-branch.
- Environment will be conda, not uv, per geospatial-framework ADR 0001; the
  `arcgis` package comes from PyPI inside the env, which that ADR allows.
