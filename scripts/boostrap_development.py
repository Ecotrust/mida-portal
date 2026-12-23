import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlparse


MANIFEST_PATH = Path(__file__).with_name("development_repositories.json")


def load_repositories():
    with MANIFEST_PATH.open(encoding="utf-8") as manifest_file:
        manifest = json.load(manifest_file)

    if not isinstance(manifest, dict):
        raise ValueError("Manifest must be a JSON object.")

    repositories = manifest.get("repositories")
    if not isinstance(repositories, list):
        raise ValueError("Manifest must contain a 'repositories' list.")

    for repository in repositories:
        if not isinstance(repository, dict) or not all(
            isinstance(repository.get(key), str) and repository[key]
            for key in ("name", "url", "path", "branch")
        ):
            raise ValueError(
                "Each repository must define non-empty name, url, path, and branch."
            )

    return repositories


def without_git_suffix(value):
    value = value.rstrip("/")
    return value[:-4] if value.lower().endswith(".git") else value


def normalized_github_url(url):
    if "://" in url:
        parsed_url = urlparse(url)
        host = parsed_url.hostname or ""
        path = parsed_url.path
    elif ":" in url:
        host, path = url.split(":", 1)
        host = host.rsplit("@", 1)[-1]
    else:
        return without_git_suffix(url).lower()

    return (host.lower(), without_git_suffix(path.strip("/")).lower())


def git_output(path, *arguments):
    return subprocess.run(
        ["git", "-C", str(path), *arguments],
        check=True,
        stdout=subprocess.PIPE,
        text=True,
    ).stdout.strip()


def prepare_repository(repository, app_root, update_existing, dry_run):
    target = (app_root / repository["path"]).resolve()
    url = repository["url"]
    branch = repository["branch"]

    if target.exists():
        if not target.is_dir() or not (target / ".git").exists():
            raise ValueError(
                f"Repository destination exists but is not a Git checkout: {target}"
            )

        origin = git_output(target, "remote", "get-url", "origin")
        if normalized_github_url(origin) != normalized_github_url(url):
            raise ValueError(
                f"{target} has origin {origin!r}; expected {url!r}."
            )

        if update_existing:
            current_branch = git_output(target, "branch", "--show-current")
            if current_branch != branch:
                raise ValueError(
                    f"{target} is on branch {current_branch!r}; "
                    f"switch to {branch!r} before updating."
                )
            changes = git_output(target, "status", "--porcelain")
            if changes:
                raise ValueError(
                    f"{target} has local changes; commit or stash them before updating."
                )
            if dry_run:
                print(f"Would fast-forward {target} from origin/{branch}")
            else:
                print(f"Fast-forwarding {target} from origin/{branch}")
                subprocess.run(
                    ["git", "-C", str(target), "pull", "--ff-only", "origin", branch],
                    check=True,
                )
        else:
            print(f"Keeping existing checkout: {target}")
        return

    if dry_run:
        print(f"Would clone {url} (branch {branch}) into {target}")
        return

    target.parent.mkdir(parents=True, exist_ok=True)
    print(f"Cloning {url} (branch {branch}) into {target}")
    subprocess.run(
        ["git", "clone", "--branch", branch, url, str(target)],
        check=True,
    )


def main():
    parser = argparse.ArgumentParser(
        description="Clone or update the repositories needed for MidA development."
    )
    parser.add_argument(
        "--update-existing",
        action="store_true",
        help="Fast-forward existing clean checkouts on their manifest branch.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show the planned clone or update operations without changing files.",
    )
    arguments = parser.parse_args()

    if shutil.which("git") is None:
        print("Git is required but was not found on PATH.", file=sys.stderr)
        return 1

    app_root = Path(__file__).resolve().parents[1]
    try:
        repositories = load_repositories()
        for repository in repositories:
            prepare_repository(
                repository,
                app_root,
                arguments.update_existing,
                arguments.dry_run,
            )
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(f"Development setup failed: {error}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
