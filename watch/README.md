# Daily check for new safety reports

Every day a GitHub Action opens the index pages in `sources.json` and compares their links with `known.json`. New links go to one GitHub issue, "New safety reports to check". Nothing is added to the website automatically.

- Add a publisher: add its page and a link pattern to `sources.json`, then run `python watch/check.py --baseline`.
- If a page blocks the check or changes its layout, the run fails and GitHub emails the repository owner. The other pages are still checked.
- Limits: it sees new links, not edits to a report that keeps its address. Some index pages show only their newest items.
- GitHub pauses scheduled runs in a public repository after 60 days without activity. Turn it back on in the Actions tab.
- Not covered yet: Goodfire (its page lists posts by script), the Google DeepMind alignment blog (it refuses GitHub's servers), Meta, xAI, Microsoft and Amazon. Check these by hand.
