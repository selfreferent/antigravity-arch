# SPDX-License-Identifier: 0BSD
"""Publish validated metadata and maintain one upstream review issue."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import urlencode
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import upstream

BRANCH = "automation/antigravity-upstream"
MARKER = "<!-- antigravity-upstream-review:v1 -->"
FILES = ("PKGBUILD", ".SRCINFO")
SHA = re.compile(r"[0-9a-f]{40}")


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def digests():
    return {name: upstream.sha256(Path(name)) for name in FILES}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def api(method, path, body=None):
    request = Request(
        "https://api.github.com/repos/" + os.environ["GITHUB_REPOSITORY"] + path,
        method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": "Bearer " + os.environ["GITHUB_TOKEN"],
                 "Accept": "application/vnd.github+json",
                 "Content-Type": "application/json",
                 "X-GitHub-Api-Version": "2022-11-28"},
    )
    with urlopen(request, timeout=30) as response:
        return json.load(response)


def release_fields(report):
    return {key: report[key] for key in ("version", "build", "sha256")}


def summarize(report, platforms):
    outcomes = [json.loads(path.read_text()) for path in platforms]
    require(len(outcomes) == 2 and {r["platform"] for r in outcomes} == {"arch", "artix"},
            "full validation requires both platforms")
    require(all(r["metadata"] == report["metadata"] for r in outcomes),
            "validation jobs built different recipe bytes")
    findings = sorted({(r["platform"], finding)
                       for r in outcomes for finding in r["findings"]})
    if findings:
        report.update(outcome="requires_review", findings=[f"{p}: {d}" for p, d in findings])
    else:
        report["validation"] = "validated"
    return report


def review(report):
    issues = []
    for page in range(1, 1001):
        batch = api("GET", f"/issues?state=all&per_page=100&page={page}")
        issues.extend(i for i in batch if "pull_request" not in i and
                      (i.get("body") or "").startswith(MARKER + "\n"))
        if len(batch) < 100:
            break
    else:
        raise ValueError("review issue search exceeded pagination limit")
    require(len(issues) <= 1, "multiple marked upstream review issues")
    issue = next(iter(issues), None)
    if report["outcome"] == "requires_review":
        details = dict(release_fields(report), findings=sorted(report["findings"]))
        fingerprint = hashlib.sha256(json.dumps(details, sort_keys=True).encode()).hexdigest()
        stamp = f"<!-- fingerprint:{fingerprint} -->"
        if issue and issue["state"] == "open" and stamp in issue["body"]:
            return
        # Treat upstream strings as data in a fenced block.
        data = json.dumps(details, sort_keys=True, indent=2).replace("`", "\\u0060")
        body = (f"{MARKER}\n{stamp}\n\nMaintainer review required.\n\n"
                f"```json\n{data}\n```\n\nBase commit: `{report['base']}`.")
        payload = {"title": f"Review upstream Antigravity {report['version']}", "body": body}
        if issue:
            api("PATCH", f"/issues/{issue['number']}", dict(payload, state="open"))
        else:
            api("POST", "/issues", payload)
    elif issue and issue["state"] == "open" and report["validation"] == "validated":
        api("PATCH", f"/issues/{issue['number']}", {"state": "closed", "state_reason": "completed"})


def reproduce(report):
    require(SHA.fullmatch(report["base"]) and git("rev-parse", "HEAD") == report["base"],
            "validation base differs from checked-out revision")
    require(not git("status", "--porcelain", "--untracked-files=no"), "checkout has tracked changes")
    recipe = Path("PKGBUILD").read_text()
    revised, replacement = upstream.derive(recipe, **{
        "version": report["version"], "build": report["build"], "digest": report["sha256"],
    })
    require(revised != recipe and replacement is report["same_version_replacement"],
            "report does not describe an eligible update")
    upstream.write_recipe(Path.cwd(), revised)
    require(digests() == report["metadata"], "reproduced metadata differs from validated bytes")
    require(set(git("diff", "--name-only", "HEAD").splitlines()) == set(FILES),
            "unexpected update paths")
    git("diff", "--check")


def publish(report):
    default = os.environ["DEFAULT_BRANCH"]
    main_ref = f"refs/heads/{default}"
    ref = f"refs/heads/{BRANCH}"

    def tip(remote_ref):
        response = git("ls-remote", "--refs", "origin", remote_ref)
        return response.split("\t", 1)[0] if response else ""

    require(report["outcome"] == "candidate" and report["validation"] == "validated",
            "publication requires a validated candidate")
    require(tip(main_ref) == report["base"], "default branch changed during validation")
    reproduce(report)
    old = tip(ref)
    owner = os.environ["GITHUB_REPOSITORY"].split("/")[0]
    query = urlencode({"state": "open", "head": f"{owner}:{BRANCH}", "per_page": 100})
    prs = api("GET", f"/pulls?{query}")
    require(len(prs) <= 1, "multiple live update pull requests")
    title = f"Update Google Antigravity to {report['version']}"
    git("add", "--", *FILES)
    git("-c", "user.name=github-actions[bot]",
        "-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com",
        "commit", "-m", title)
    require(tip(main_ref) == report["base"], "default branch changed before publication")
    git("push", f"--force-with-lease={ref}:{old}", "origin", f"HEAD:{ref}")
    warning = "**Google replaced the artifact at the same version. Review the replacement before merging.**\n\n"
    body = warning if report["same_version_replacement"] else ""
    body += (f"Google build `{report['build']}`, SHA-256 `{report['sha256']}`.\n\n"
             "Full Artix and Arch builds, payload comparison, package installation, "
             "and reviewed namcap checks passed.\n\nMaintainer review and merge required.")
    payload = {"title": title, "body": body, "base": default}
    if prs:
        result = api("PATCH", f"/pulls/{prs[0]['number']}", payload)
    else:
        result = api("POST", "/pulls", dict(payload, head=BRANCH))
    print(result["html_url"])


def main():
    action, *args = sys.argv[1:]
    if action == "prepare":
        path = Path(args[0])
        report = json.loads(path.read_text())
        report.update(base=git("rev-parse", "HEAD"), metadata=digests(), validation="pending")
        path.write_text(json.dumps(report) + "\n")
    elif action == "candidate":
        report = json.loads(Path(args[0]).read_text())
        if report["outcome"] == "candidate":
            reproduce(report)
        else:
            require(report["outcome"] == "no_change" and git("rev-parse", "HEAD") == report["base"]
                    and digests() == report["metadata"], "invalid current-version handoff")
    elif action == "result":
        platform, source, target = args
        result = {"platform": platform, "metadata": digests(),
                  "findings": json.loads(Path(source).read_text())}
        Path(target).write_text(json.dumps(result) + "\n")
    elif action == "summarize":
        source, target, *platforms = map(Path, args)
        report = json.loads(source.read_text())
        if report["outcome"] != "requires_review":
            report = summarize(report, platforms)
        target.write_text(json.dumps(report) + "\n")
    elif action in {"review", "publish"}:
        report = json.loads(Path(args[0]).read_text())
        (review if action == "review" else publish)(report)
    else:
        raise ValueError(f"unknown automation action: {action}")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, subprocess.CalledProcessError) as error:
        sys.exit(f"error: {error}")
