"""Run individual VERT mutants against the complete Django or Vitest suite."""

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path
from shutil import copy2


ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Mutant:
    id: str
    operator: str
    file: str
    unit: str
    original: str
    replacement: str

    @property
    def suite(self):
        return "frontend" if self.file.startswith("frontend/") else "django"


MUTANTS = (
    Mutant("M01", "Return value replacement", "apps/vert_core/access.py", "Access.visits",
           "return visits.filter(clinic_id=self.clinic_id) if self.clinic_id is not None else visits",
           "return visits"),
    Mutant("M02", "Statement deletion", "apps/vert_core/frontend_api.py", "write_visit",
           '        if body.get("clinician_id") is not None:\n'
           '            fixed_association(body, "clinician_id", request.user.pk)\n', ""),
    Mutant("M03", "Boolean constant replacement", "apps/vert_core/frontend_api.py", "endpoint.checked",
           "allowed = access.can_write(request, resource)", "allowed = True"),
    Mutant("M04", "Predicate replacement", "apps/vert_core/frontend_records.py", "personal_recent_records",
           'When(updated_by=request.user, then="updated_at")',
           'When(updated_by__isnull=False, then="updated_at")'),
    Mutant("M05", "Arithmetic operator replacement", "apps/vert_core/frontend_records.py", "dashboard",
           '"upcoming_visit_count": len(upcoming_visits),', '"upcoming_visit_count": len(upcoming_visits) + 1,'),
    Mutant("M06", "Predicate replacement", "apps/vert_core/models.py", "Pet.clean",
           "if self.reproductive_status in self.Reproductive.for_sex(self.sex):",
           "if self.reproductive_status in self.Reproductive.values:"),
    Mutant("M07", "Statement deletion", "frontend/src/components/PetCombobox.jsx", "PetCombobox",
           "query?.trim().toLowerCase()", "query?.toLowerCase()"),
    Mutant("M08", "Statement deletion", "frontend/src/components/PetCombobox.jsx", "PetCombobox",
           "query?.trim().toLowerCase()", "query?.trim()"),
    Mutant("M09", "Logical operator replacement", "frontend/src/utils/validation.js", "validReproductiveStatus",
           "sex === 'female' && status === 'spayed'", "sex === 'female' || status === 'spayed'"),
    Mutant("M10", "Relational operator replacement", "frontend/src/utils/validation.js", "validate",
           "field.required &&\n      (text === '' || text === null || text === undefined)",
           "field.required &&\n      (text !== '' || text === null || text === undefined)"),
    Mutant("M11", "Conditional negation", "apps/vert_core/frontend_api.py", "write_visit",
           '            if body.get("clinic_id") is not None:\n'
           '                fixed_association(body, "clinic_id", assignment.clinic_id)',
           '            if body.get("clinic_id") is None:\n'
           '                fixed_association(body, "clinic_id", assignment.clinic_id)'),
    Mutant("M12", "Predicate replacement", "frontend/src/utils/phone.js", "formatPhone",
           "if (start.startsWith('+') && !start.startsWith('+1')) return text;",
           "if (start.startsWith('+') && !start.startsWith('+')) return text;"),
    Mutant("M13", "Return value replacement", "frontend/src/utils/phone.js", "formatPhone",
           "if (national.length > 10) return text;",
           "if (national.length > 10) return national.slice(0, 10);"),
    Mutant("M14", "Statement deletion", "frontend/src/components/ui.jsx", "formatPhoneInput",
           "  input.setSelectionRange(caret, caret);\n", ""),
    Mutant("M15", "Predicate replacement", "apps/vert_core/normalize.py", "normalize_phone",
           r'if re.fullmatch(r"\+1[2-9][0-9]{9}", text):',
           r'if re.fullmatch(r"\+1[0-9][0-9]{9}", text):'),
    Mutant("M16", "Relational operator replacement", "frontend/src/utils/phone.js", "formatPhone",
           "if (national.length <= 3)", "if (national.length < 3)"),
)


def snapshot(destination):
    listing = subprocess.check_output(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z",
         "--", "apps", "frontend", "templates", "vert", "manage.py"],
        cwd=ROOT,
    )
    for name in listing.decode("utf-8").split("\0"):
        source = ROOT / name
        if name and source.is_file():
            target = destination / name
            target.parent.mkdir(parents=True, exist_ok=True)
            copy2(source, target)


def link_frontend_dependencies(work):
    source = ROOT / "frontend/node_modules"
    if not source.is_dir():
        raise SystemExit("Install frontend dependencies before running the mutation tests.")
    target = work / "frontend/node_modules"
    if os.name == "nt":
        result = subprocess.run(["cmd.exe", "/d", "/c", "mklink", "/J", str(target), str(source)],
                                capture_output=True, text=True)
        if result.returncode:
            raise SystemExit(f"Could not link the frontend dependencies.\n{result.stdout}{result.stderr}")
    else:
        target.symlink_to(source, target_is_directory=True)
    return target


def digest(path):
    return hashlib.sha256((ROOT / path).read_bytes()).hexdigest()


def run_suite(work, suite, timeout, frontend_image):
    if suite == "django":
        command = [sys.executable, "manage.py", "test", "--settings=vert.frontend_test_settings",
                   "--noinput", "--verbosity", "2"]
        cwd = work
    else:
        cwd = work / "frontend"
        output = cwd / "vitest-results.json"
        output.unlink(missing_ok=True)
        command = ["node", "node_modules/vitest/vitest.mjs", "run", "--maxWorkers", "1",
                   "--testTimeout", "15000",
                   "--reporter=json", "--outputFile", str(output)]
        if frontend_image:
            command = [
                "docker", "run", "--rm", "--network", "none", "--workdir", "/app/frontend",
                "--mount", f"type=bind,source={cwd},target=/mutation-suite",
                frontend_image, "sh", "-ec",
                "cp -R /mutation-suite/. .\n"
                "exec node node_modules/vitest/vitest.mjs run --maxWorkers 1 --testTimeout 15000 "
                "--reporter=json --outputFile /mutation-suite/vitest-results.json",
            ]
    try:
        result = subprocess.run(command, cwd=cwd, capture_output=True, text=True,
                                encoding="utf-8", errors="replace", timeout=timeout)
    except subprocess.TimeoutExpired:
        return {"status": "timed out", "executed": None, "failed_tests": []}

    log = result.stdout + result.stderr
    if suite == "django":
        total = re.search(r"Ran (\d+) tests? in", log)
        executed = int(total[1]) if total else 0
        failed_tests = {
            qualified if qualified.endswith(f".{test}") else f"{qualified}.{test}"
            for test, qualified in
            re.findall(r"^(?:FAIL|ERROR): (test_\w+) \(([\w.]+)\)", log, re.MULTILINE)
        }
    elif output.is_file():
        data = json.loads(output.read_text(encoding="utf-8"))
        executed = data["numPassedTests"] + data["numFailedTests"]
        suite_errors = [file["message"] for file in data["testResults"] if file.get("message")]
        if suite_errors:
            log += "\n" + "\n".join(suite_errors)
        failed_tests = {
            f"{Path(file['name']).name} > {case['fullName']}"
            for file in data["testResults"] for case in file["assertionResults"]
            if case["status"] == "failed"
        }
    else:
        executed, failed_tests = 0, set()

    if result.returncode == 0 and executed and not failed_tests:
        status = "passed"
    elif failed_tests:
        status = "failed"
    else:
        status = "invalid"
    return {"status": status, "executed": executed, "failed_tests": sorted(failed_tests),
            "exit_code": result.returncode, "command": command, "log": log}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / ".backend-test/mutation-results.json")
    parser.add_argument("--timeout", type=int, default=300, help="Per-suite timeout in seconds")
    parser.add_argument("--suite", choices=("all", "django", "frontend"), default="all")
    parser.add_argument("--frontend-image", help="Local Docker image built with the Dockerfile's frontend target")
    args = parser.parse_args()
    selected = [m for m in MUTANTS if args.suite in {"all", m.suite}]
    originals = {m.file: digest(m.file) for m in selected}
    results = {"baseline": {}, "mutants": [], "restored": {}}
    args.output.parent.mkdir(parents=True, exist_ok=True)

    def record():
        args.output.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")

    with tempfile.TemporaryDirectory(prefix="vert-mutation-", dir=args.output.parent.resolve()) as directory:
        work = Path(directory)
        snapshot(work)
        needs_frontend_link = not args.frontend_image and any(m.suite == "frontend" for m in selected)
        dependencies = link_frontend_dependencies(work) if needs_frontend_link else None
        try:
            for suite in dict.fromkeys(m.suite for m in selected):
                baseline = run_suite(work, suite, args.timeout, args.frontend_image)
                results["baseline"][suite] = baseline
                record()
                print(f"{suite} baseline: {baseline['status']} ({baseline['executed']})", flush=True)
                if baseline["status"] != "passed":
                    raise SystemExit(f"The {suite} baseline must pass before mutation testing. See {args.output}.")
                for mutant in (m for m in selected if m.suite == suite):
                    path = work / mutant.file
                    source = path.read_text(encoding="utf-8")
                    if source.count(mutant.original) != 1:
                        raise SystemExit(f"{mutant.id}: mutation site must occur exactly once in {mutant.file}")
                    path.write_text(source.replace(mutant.original, mutant.replacement), encoding="utf-8")
                    try:
                        run = run_suite(work, suite, args.timeout, args.frontend_image)
                    finally:
                        copy2(ROOT / mutant.file, path)
                    status = {"passed": "survived", "failed": "killed"}.get(run["status"], run["status"])
                    if status in {"killed", "survived"} and run["executed"] != baseline["executed"]:
                        status = "invalid"
                        run["reason"] = "The runner did not execute the full baseline test count."
                    results["mutants"].append({**asdict(mutant), **run, "suite": suite, "status": status})
                    record()
                    print(f"{mutant.id}: {status} ({len(run['failed_tests'])} failing cases)", flush=True)
                restored = run_suite(work, suite, args.timeout, args.frontend_image)
                results["restored"][suite] = restored
                record()
                print(f"{suite} restored: {restored['status']} ({restored['executed']})", flush=True)
                if restored["status"] != "passed" or restored["executed"] != baseline["executed"]:
                    raise SystemExit(f"The restored {suite} suite failed. See {args.output}.")
        finally:
            if dependencies:
                dependencies.rmdir() if os.name == "nt" else dependencies.unlink()
    results["source_files_unchanged"] = all(digest(path) == value for path, value in originals.items())
    record()
    if not results["source_files_unchanged"]:
        raise SystemExit("A source file in the working tree changed during the run.")
    print(f"Results: {args.output}", flush=True)


if __name__ == "__main__":
    main()
