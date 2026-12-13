#!/usr/bin/env python
"""Generate the endpoint reference section of docs/API_DOCUMENTATION.md from the application itself.

Access level, CSRF and rate-limit columns are derived from each route's FastAPI dependencies, and parameters and
bodies from the OpenAPI schema, so the reference cannot drift from the code.
Usage: python scripts/gen_api_reference.py > docs/api_reference.generated.md
"""
from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "backend"))

from app.api.routes import (admin, auth, chat, collections, directory, documents, health, indexing,  # noqa: E402
                            knowledge, sources)
from app.main import create_app  # noqa: E402

MODULES = [("Health", health), ("Public chat", chat), ("Public directory", directory), ("Authentication", auth),
           ("Documents and verification", documents), ("Knowledge records and JSON", knowledge),
           ("Sources", sources), ("Collection runs", collections), ("Indexing", indexing),
           ("Administration and reports", admin)]
ROLE = {"viewer": "Admin: viewer or higher", "knowledge_admin": "Admin: knowledge_admin or higher",
        "super_admin": "Admin: super_admin", "current_admin": "Admin: any signed-in role"}
LIMIT = {"chat_limit": "chat (20/min, 300/day per client)", "public_limit": "public (120/min per client)",
         "login_limit": "login (10/min per client)"}


def dep_names(dependant, acc=None) -> set[str]:
    """Names of all dependencies; role checks are matched by identity (they come from one factory)."""
    from app.api import deps
    by_id = {id(deps.viewer): "viewer", id(deps.knowledge_admin): "knowledge_admin", id(deps.super_admin): "super_admin"}
    acc = acc if acc is not None else set()
    for d in dependant.dependencies:
        acc.add(by_id.get(id(d.call), getattr(d.call, "__name__", "")))
        dep_names(d, acc)
    return acc


def schema_name(s: dict) -> str:
    if not s:
        return "-"
    if "$ref" in s:
        return s["$ref"].rsplit("/", 1)[-1]
    if s.get("type") == "array":
        return f"list of {schema_name(s.get('items', {}))}"
    if "anyOf" in s:
        return " or ".join(schema_name(x) for x in s["anyOf"] if x.get("type") != "null")
    return s.get("type", "object")


def main() -> None:
    spec = create_app(warm_up=False).openapi()
    out = ["## Endpoint Reference (generated from the application)\n",
           "Access: who may call the endpoint. CSRF: whether the X-CSRF-Token header must match the sbl_csrf cookie. "
           "Limit: the rate-limit bucket applied by the API (Nginx applies an additional coarse per-IP limit).\n"]
    n = 0
    for title, mod in MODULES:
        rows = []
        for r in mod.router.routes:
            names = dep_names(r.dependant)
            for m in sorted(r.methods - {"HEAD", "OPTIONS"}):
                op = spec["paths"].get(r.path, {}).get(m.lower(), {})
                access = next((ROLE[k] for k in ("super_admin", "knowledge_admin", "viewer", "current_admin") if k in names), "Public")
                if r.path.endswith(("/auth/login", "/auth/refresh", "/auth/logout")):
                    access = "Public (credentials or refresh cookie)"
                csrf = "yes" if access.startswith("Admin") and m != "GET" else "no"
                limit = ", ".join(LIMIT[k] for k in LIMIT if k in names) or "-"
                params = ", ".join(f"{p['name']}{'' if p.get('required') else '?'}" for p in op.get("parameters", []))
                body = "-"
                rb = op.get("requestBody", {}).get("content", {})
                if rb:
                    ct, c = next(iter(rb.items()))
                    body = f"{schema_name(c.get('schema', {}))} ({ct})"
                resp = op.get("responses", {})
                ok = next((k for k in resp if k.startswith("2")), "200")
                rschema = schema_name(resp.get(ok, {}).get("content", {}).get("application/json", {}).get("schema", {}))
                doc = (r.endpoint.__doc__ or op.get("summary") or "").strip().splitlines()[0] if (r.endpoint.__doc__ or op.get("summary")) else ""
                rows.append(f"| {m} | `{r.path}` | {access} | {csrf} | {limit} | {params or '-'} | {body} | {ok}: {rschema} | {doc.replace('|', '/')} |")
                n += 1
        out.append(f"### {title}\n")
        out.append("| Method | Path | Access | CSRF | Limit | Parameters | Body | Success | Purpose |")
        out.append("|---|---|---|---|---|---|---|---|---|")
        out += rows
        out.append("")
    out.append(f"Total operations: {n}.\n")
    out.append("### Schemas\n")
    for name, s in sorted(spec.get("components", {}).get("schemas", {}).items()):
        if name.startswith(("HTTPValidationError", "ValidationError", "Body_")):
            continue
        props = s.get("properties", {})
        req = set(s.get("required", []))
        fields = ", ".join(f"{k}{'' if k in req else '?'}: {schema_name(v) if ('$ref' in v or 'anyOf' in v or v.get('type') == 'array') else v.get('type', 'any')}"
                           for k, v in props.items())
        out.append(f"- **{name}**: {fields or s.get('type', '')}")
    print("\n".join(out))


if __name__ == "__main__":
    main()
