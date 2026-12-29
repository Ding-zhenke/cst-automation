"""One owned temporary project -> native CST export -> Blender -> independent readback."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import time


def digest(path):
    with path.open("rb") as stream:
        sha = hashlib.sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            sha.update(block)
        return sha.hexdigest()


def convert(blender, manifest, output):
    script = Path(__file__).with_name("blend.py").resolve()
    for mode in ("build", "check"):
        command = [blender, "--background", "--factory-startup", "--disable-autoexec"]
        if mode == "check":
            command.append(str(output))
        command.extend(["--python-exit-code", "1", "--python", str(script),
                        "--", mode, str(manifest), str(output)])
        log = output.with_suffix(f".{mode}.log")
        with log.open("wb") as stream:
            process = subprocess.run(command, stdout=stream, stderr=subprocess.STDOUT,
                                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if process.returncode:
            raise RuntimeError(f"Blender {mode} exited {process.returncode}, see {log}")
    return json.loads(output.with_suffix(".check.json").read_text(encoding="utf-8"))


def main():
    from views import find_blender
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--source", type=Path)
    group.add_argument("--manifest", type=Path)
    parser.add_argument("--reference", type=Path)
    parser.add_argument("--project-id")
    parser.add_argument("--blender", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    output = args.output.resolve()
    executable = find_blender(args.blender)
    if output.suffix != ".blend" or not executable:
        parser.error("Provide Blender executable and a new .blend path")
    output.parent.mkdir(exist_ok=True, parents=True)
    receipt = output.with_suffix(".receipt.json")
    for path in (output, receipt, output.with_suffix(".check.json"),
                 output.with_suffix(".check.log"), output.with_suffix(".build.log")):
        if path.exists():
            raise FileExistsError(path)
    evidence = {"blend": str(output), "jobs": {}}

    def record():
        receipt.write_text(json.dumps(evidence, indent=2, ensure_ascii=False), encoding="utf-8")

    def submit(op, **params):
        request = f"{project}-{op}"
        job = manager.submit(*auth, request, op, dict(project_id=project, **params))
        evidence["jobs"][op] = job["job_id"]
        record()
        print(op, job["job_id"], flush=True)
        while job["status"] in ("queued", "running"):
            time.sleep(1)
            job = manager.job(*auth, job["job_id"])
        if job["status"] != "succeeded":
            raise RuntimeError(f"{op} {job['status']}: {str(job['error'])[:320]}")
        return job["result"]

    if args.source:
        from tpc_service.sessions.manager import SessionManager
        if not args.reference or not args.project_id:
            parser.error("Native export requires --reference and --project-id")
        ref = json.loads(args.reference.read_text(encoding="utf-8"))
        project = args.project_id
        manager = SessionManager(ref["root"])
        auth = ref["session_id"], ref["credential"]
        status = manager.status(*auth)
        if (status["status"] not in ("allocated", "ready") or status["projects"]
                or project in status.get("retired_projects", {})
                or any(j["status"] in ("queued", "running", "needs_reconcile") for j in status["jobs"])):
            raise RuntimeError("Inspect existing session and original jobs before export")
        source = args.source.resolve(strict=True)
        if source.suffix.lower() != ".cst" or source.with_suffix("") in output.parents:
            parser.error("Use an existing .cst and an output outside its companion directory")
        evidence.update(session_id=auth[0], source=str(source), source_sha256=digest(source))
        record()
        copied = submit("import_project", lifetime="temporary", source_path=str(source),
                        copy_reason="Independent copy for Blender solid export")["project"]
        if Path(copied["path"]).resolve() == source or copied["source_path"] != str(source):
            raise RuntimeError("Unexpected working project")
        exported = submit("export_solid_stl")
        manifest = Path(exported["path"])
        if digest(manifest) != exported["sha256"] or exported["saved_digest"] != copied["saved_digest"]:
            raise RuntimeError("Manifest or project identity changed")
        evidence.update(copy_sha256=copied["saved_digest"])
    else:
        manifest = args.manifest.resolve(strict=True)
    evidence.update(manifest=str(manifest), manifest_sha256=digest(manifest))
    record()
    report = convert(executable, manifest, output)
    evidence.update(blend_sha256=digest(output), objects=len(report["parts"]),
                    triangles=report["triangles"], max_error_mm=report["max_error_mm"])
    record()
    if args.source:
        closed = submit("close_project", release_if_empty=True)
        evidence["close"] = closed
        evidence["source_unchanged"] = digest(source) == evidence["source_sha256"]
        record()
        if not all(closed.get(k) for k in ("saved", "tab_closed", "retired", "environment_closed")):
            raise RuntimeError(f"Review close receipt: {receipt}")
        if not evidence["source_unchanged"]:
            raise RuntimeError("Source archive changed during export")
    print(output, evidence["objects"], "objects,", evidence["triangles"], "triangles")


if __name__ == "__main__":
    main()
