"""
Flow API routes.

POST /api/flow    — compile a service from an uploaded file into Flow IR JSON
POST /api/services — list all services in an uploaded file
POST /api/xref    — where-used / unused-object report (ClearPass)
POST /api/coverage — anonymous feature-usage counts (ClearPass)
GET  /api/health  — liveness check

Supports ClearPass (TipsContents) and Cisco ISE (Root/policysets) XML exports,
and ClearPass DB backups (tipsdb .pgdump, PostgreSQL custom format).
Format is auto-detected from the file contents.
"""
from __future__ import annotations

import os
import tempfile
from pathlib import Path
from xml.etree.ElementTree import ParseError as XMLParseError

import defusedxml.common

from fastapi import APIRouter, File, HTTPException, Query, UploadFile

from api.schemas import (
    FlowEdgeSchema,
    FlowIRSchema,
    FlowNodeSchema,
    HealthResponse,
    PolicyDetailsSchema,
    ServiceListResponse,
    ServiceSummary,
    XrefResponse,
)
from src.flow_ir import compile_service
from src.ise_flow_ir import ise_compile_policy_set
from src.ise_parser import ise_parse
from src.ise_policy_ir import ise_build
from src.parser import parse
from src.pgdump_parser import parse_pgdump
from src.pgdump_reader import PgDumpError, PgRestoreNotFound, is_pgdump
from src.policy_details import build_clearpass_details, build_ise_details, uninterpreted_notes
from src.coverage import coverage_report
from src.xref import build_xref
from src.policy_ir import build

router = APIRouter()

MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB (XML exports)
# DB backups are larger; keep in step with client_max_body_size in frontend/nginx.conf.
MAX_PGDUMP_BYTES = int(os.environ.get("PV_MAX_PGDUMP_MB", "100")) * 1024 * 1024
_PGDUMP_EXTENSIONS = {".pgdump", ".dump"}
_ALLOWED_EXTENSIONS = {".xml"} | _PGDUMP_EXTENSIONS


def _check_upload(file: UploadFile) -> None:
    """Raise 415 if the file is not an .xml export or a .pgdump/.dump DB backup."""
    ext = Path(file.filename or "").suffix.lower()
    if ext not in _ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=415,
            detail="Only .xml exports and .pgdump/.dump ClearPass DB backups are accepted.",
        )


def _read_upload(file: UploadFile) -> bytes:
    """Read upload into memory, raising 413 if it exceeds the limit for its type."""
    is_dump = Path(file.filename or "").suffix.lower() in _PGDUMP_EXTENSIONS
    limit = MAX_PGDUMP_BYTES if is_dump else MAX_UPLOAD_BYTES
    data = file.file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(
            status_code=413,
            detail=f"Upload exceeds the {limit // (1024 * 1024)} MB limit.",
        )
    return data


def _detect_format(data: bytes) -> str:
    """Detect ClearPass XML, ISE XML or a ClearPass DB backup from the content."""
    if is_pgdump(data):
        return "pgdump"
    snippet = data[:2000].decode("utf-8", errors="ignore")
    if "<policysets>" in snippet or "<radiusPolicySets>" in snippet:
        return "ise"
    if "avendasys.com" in snippet or "TipsContents" in snippet:
        return "clearpass"
    raise HTTPException(
        status_code=422,
        detail="Unrecognized file (not a ClearPass or ISE XML export, or a ClearPass DB backup).",
    )


def _parse_and_build_clearpass(data: bytes, filename: str):
    """Parse ClearPass XML bytes into (raw, ir). Raises 4xx on error."""
    with tempfile.NamedTemporaryFile(suffix=".xml", delete=False) as tmp:
        tmp.write(data)
        tmp_path = Path(tmp.name)
    try:
        raw = parse(tmp_path)
        ir = build(raw, source_file=filename)
    except (XMLParseError, defusedxml.common.DefusedXmlException) as exc:
        raise HTTPException(status_code=422, detail=f"Invalid XML: {exc}") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail="Processing error.") from exc
    finally:
        tmp_path.unlink(missing_ok=True)
    return raw, ir


def _parse_and_build_pgdump(data: bytes, filename: str):
    """Read a ClearPass DB backup into (raw, ir). The upload is spooled to a
    temp file (pg_restore needs a seekable archive) and deleted afterwards."""
    with tempfile.NamedTemporaryFile(suffix=".pgdump", delete=False) as tmp:
        tmp.write(data)
        tmp_path = Path(tmp.name)
    try:
        raw = parse_pgdump(tmp_path)
        ir = build(raw, source_file=filename)
    except PgRestoreNotFound as exc:
        raise HTTPException(
            status_code=500,
            detail="This server cannot read DB backups: the PostgreSQL client (pg_restore) is not installed.",
        ) from exc
    except PgDumpError as exc:
        raise HTTPException(status_code=422, detail=f"Invalid ClearPass DB backup: {exc}") from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail="Processing error.") from exc
    finally:
        tmp_path.unlink(missing_ok=True)
    return raw, ir


def _parse_and_build_ise(data: bytes, filename: str):
    """Parse ISE XML bytes into (raw, ir). Raises 4xx on error."""
    with tempfile.NamedTemporaryFile(suffix=".xml", delete=False) as tmp:
        tmp.write(data)
        tmp_path = Path(tmp.name)
    try:
        raw = ise_parse(tmp_path)
        ir = ise_build(raw, source_file=filename)
    except (XMLParseError, defusedxml.common.DefusedXmlException) as exc:
        raise HTTPException(status_code=422, detail=f"Invalid XML: {exc}") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail="Processing error.") from exc
    finally:
        tmp_path.unlink(missing_ok=True)
    return raw, ir


def _flow_ir_to_schema(flow, warnings: list[str], details: PolicyDetailsSchema | None = None) -> FlowIRSchema:
    nodes = [
        FlowNodeSchema(
            id=n.id,
            type=n.type,
            label=n.label,
            sub_label=n.sub_label,
            trace_rule_id=n.trace_rule_id,
            rank_group=n.rank_group,
        )
        for n in flow.nodes
    ]
    edges = [
        FlowEdgeSchema(from_id=e.from_id, to_id=e.to_id, label=e.label, reason=e.reason)
        for e in flow.edges
    ]
    return FlowIRSchema(
        service_id=flow.service_id,
        service_name=flow.service_name,
        service_type=flow.service_type,
        nodes=nodes,
        edges=edges,
        warnings=warnings,
        details=details,
    )


@router.get("/health", response_model=HealthResponse)
async def health():
    return HealthResponse(status="ok")


@router.post("/services", response_model=ServiceListResponse)
async def list_services(file: UploadFile = File(...)):
    """Return the list of services (or ISE policy sets) found in the uploaded XML file."""
    _check_upload(file)
    data = _read_upload(file)
    fmt = _detect_format(data)

    if fmt == "ise":
        _, ir = _parse_and_build_ise(data, file.filename or "")
        services = [
            ServiceSummary(
                id=ps.id, name=ps.name, description=ps.description,
                service_type=ps.set_type, enabled=ps.enabled, export_order=i,
            )
            for i, ps in enumerate(ir.policy_sets)
        ]
    else:
        build_fn = _parse_and_build_pgdump if fmt == "pgdump" else _parse_and_build_clearpass
        _, ir = build_fn(data, file.filename or "")
        services = [
            ServiceSummary(
                id=s.id, name=s.name, description=s.description,
                service_type=s.service_type, enabled=s.enabled,
                template=s.template, is_category=s.is_category,
                export_order=s.export_order, precedence=s.precedence,
            )
            for s in ir.services.values()
        ]

    if not services:
        raise HTTPException(status_code=422, detail="No services found in the uploaded file.")
    return ServiceListResponse(services=services)


@router.post("/flow", response_model=FlowIRSchema)
async def get_flow(
    file: UploadFile = File(...),
    service: str | None = Query(default=None, description="Service ID to render. Defaults to the first service."),
    include_details: bool = Query(default=False, description="Include detailed rule data for inspector and appendix export."),
):
    """Compile an uploaded XML file into a Flow IR for rendering."""
    _check_upload(file)
    data = _read_upload(file)
    fmt = _detect_format(data)

    if fmt == "ise":
        _, ir = _parse_and_build_ise(data, file.filename or "")
        if not ir.policy_sets:
            raise HTTPException(status_code=422, detail="No policy sets found in the uploaded XML.")
        if service:
            ps = next((p for p in ir.policy_sets if p.id == service), None)
            if ps is None:
                available = [p.id for p in ir.policy_sets]
                raise HTTPException(
                    status_code=404,
                    detail=f"Policy set '{service}' not found. Available: {available}",
                )
        else:
            ps = ir.policy_sets[0]
        flow = ise_compile_policy_set(ps, ir)
        details = PolicyDetailsSchema.model_validate(build_ise_details(ps, ir)) if include_details else None
        return _flow_ir_to_schema(flow, ir.warnings, details)

    else:
        build_fn = _parse_and_build_pgdump if fmt == "pgdump" else _parse_and_build_clearpass
        _, ir = build_fn(data, file.filename or "")
        if not ir.services:
            raise HTTPException(status_code=422, detail="No services found in the uploaded file.")
        if service:
            svc = ir.services.get(service)
            if svc is None:
                available = list(ir.services.keys())
                raise HTTPException(
                    status_code=404,
                    detail=f"Service '{service}' not found. Available: {available}",
                )
        else:
            svc = next(iter(ir.services.values()))
        flow = compile_service(svc, ir)
        details = PolicyDetailsSchema.model_validate(build_clearpass_details(svc, ir)) if include_details else None
        return _flow_ir_to_schema(flow, ir.warnings + uninterpreted_notes(svc, ir), details)


@router.post("/xref", response_model=XrefResponse)
async def get_xref(file: UploadFile = File(...)):
    """Where-used and unused-object report for a ClearPass export or DB backup."""
    _check_upload(file)
    data = _read_upload(file)
    fmt = _detect_format(data)
    if fmt == "ise":
        raise HTTPException(status_code=422, detail="The configuration report is available for ClearPass files only.")
    build_fn = _parse_and_build_pgdump if fmt == "pgdump" else _parse_and_build_clearpass
    _, ir = build_fn(data, file.filename or "")
    return XrefResponse.model_validate(build_xref(ir))


@router.post("/coverage")
async def get_coverage(file: UploadFile = File(...)) -> dict:
    """Anonymous coverage report: which features the file uses, as counts only
    (no names, descriptions or values) — safe to share for prioritising support."""
    _check_upload(file)
    data = _read_upload(file)
    fmt = _detect_format(data)
    if fmt == "ise":
        raise HTTPException(status_code=422, detail="The coverage report is available for ClearPass files only.")
    build_fn = _parse_and_build_pgdump if fmt == "pgdump" else _parse_and_build_clearpass
    raw, ir = build_fn(data, file.filename or "")
    return coverage_report(raw, ir)
