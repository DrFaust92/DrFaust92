"""Render README.md from templates/README.md.tpl using the GitHub API."""
import datetime
import json
import os
import pathlib
import urllib.request

LOGIN = "DrFaust92"
PROFILE_REPO = f"{LOGIN}/{LOGIN}"
RELEASES, PULLS = 5, 10
QUERY = """
query($login: String!) {
  user(login: $login) {
    repositoriesContributedTo(first: 100, includeUserRepositories: true, contributionTypes: [COMMIT], privacy: PUBLIC) {
      nodes {
        nameWithOwner url description isPrivate
        releases(first: 10, orderBy: {field: CREATED_AT, direction: DESC}) {
          nodes { tagName url publishedAt isDraft isPrerelease }
        }
      }
    }
    pullRequests(first: 50, orderBy: {field: CREATED_AT, direction: DESC}) {
      nodes { title url createdAt repository { nameWithOwner url isPrivate } }
    }
  }
}
"""


def fetch():
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": LOGIN}}).encode(),
        headers={"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        body = json.load(response)
    # Repositories the token can't read come back as null next to an error, so keep the rest
    for message in {error["message"] for error in body.get("errors", [])}:
        print(f"::warning::{message}")
    return body["data"]["user"]


def ago(timestamp):
    day = datetime.date.fromisoformat(timestamp[:10])
    days = (datetime.datetime.now(datetime.timezone.utc).date() - day).days
    if days < 1:
        return "today"
    for size, unit in ((30, "month"), (7, "week"), (1, "day")):
        if days >= size:
            count = days // size
            return f"{count} {unit}{'s' if count > 1 else ''} ago"


def releases(user):
    latest = []
    for repo in user["repositoriesContributedTo"]["nodes"]:
        if not repo or repo["isPrivate"]:
            continue
        stable = [r for r in repo["releases"]["nodes"] if r and not r["isDraft"] and not r["isPrerelease"]]
        if stable:
            latest.append((max(stable, key=lambda r: r["publishedAt"]), repo))
    latest.sort(key=lambda pair: pair[0]["publishedAt"], reverse=True)
    for release, repo in latest[:RELEASES]:
        description = f" - {repo['description']}" if repo["description"] else ""
        yield (f"- [{repo['nameWithOwner']}]({repo['url']}) "
               f"([{release['tagName']}]({release['url']}), {ago(release['publishedAt'])}){description}")


def pulls(user):
    public = [p for p in user["pullRequests"]["nodes"]
              if p and not p["repository"]["isPrivate"] and p["repository"]["nameWithOwner"] != PROFILE_REPO]
    for pull in public[:PULLS]:
        repo = pull["repository"]
        yield f"- [{pull['title']}]({pull['url']}) on [{repo['nameWithOwner']}]({repo['url']}) ({ago(pull['createdAt'])})"


def main():
    user = fetch()
    text = pathlib.Path("templates/README.md.tpl").read_text()
    for placeholder, lines in (("RELEASES_PLACEHOLDER", list(releases(user))), ("PULL_REQUESTS_PLACEHOLDER", list(pulls(user)))):
        # Fail instead of publishing a README with an empty section
        if not lines or text.count(placeholder) != 1:
            raise SystemExit(f"{placeholder}: {len(lines)} entries, found {text.count(placeholder)} times in the template")
        text = text.replace(placeholder, "\n".join(lines))
    pathlib.Path("README.md").write_text(text)


if __name__ == "__main__":
    main()
