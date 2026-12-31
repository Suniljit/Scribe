# ADR-0025: Summary templates the user can change

Status: accepted

## Context

The five summary templates were fixed in code. The user wants to read them,
change them and add new ones.

## Decisions

**Built-in templates stay in code, and the user's changes are saved on top** in
`summary-templates.json`, so a changed one can be put back and an unchanged one
keeps improving with updates. A changed one no longer does. Built-in templates
can't be deleted, so there is always a template to fall back on.

**Every template has To-dos**, which the To-dos page is built from. Its heading
is fixed; its place and instructions can change. Scribe also keeps "Marked
moments" for itself.

**The user never names the model's fields.** A section's key comes from its
heading, and a built-in heading keeps its built-in key, so pasted summaries
still understand other names for it.

**Saved summaries don't refer back to their template** for their sections, so
editing or deleting a template changes nothing already written.

Not measured: how well the local model follows a user's own instructions.
