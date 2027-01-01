"""Find safety reports that are linked from a publisher's index page but not yet known.

  python watch/check.py              print what is new, change nothing
  python watch/check.py --baseline   save everything found now as known
  python watch/check.py --post       also write new links to the GitHub inbox issue

Nothing here edits the website. A new link only goes to the inbox, where it
waits until someone reads the report and checks its claims.
"""
import html, json, os, re, sys, urllib.request
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit

HERE = Path(__file__).parent
KNOWN = HERE / 'known.json'
INBOX = 'New safety reports to check'
BOT = 'github-actions[bot]'


def key(url):
    """One spelling per page, so http/https, www, queries and slashes do not look new."""
    u = urlsplit(url)
    path = re.sub(r'/index\.html$', '', u.path).rstrip('/')
    return u.netloc.lower().removeprefix('www.') + path


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.found, self.open = [], None

    def handle_starttag(self, tag, attrs):
        if tag == 'a' and (href := dict(attrs).get('href')):
            self.open = [href, '']
            self.found.append(self.open)

    def handle_endtag(self, tag):
        if tag == 'a':
            self.open = None

    def handle_data(self, text):
        if self.open:
            self.open[1] += ' ' + text


def read_links(body, base):
    if re.search(r'<rss|<feed', body[:1000]):
        links = []
        for item in re.findall(r'<item>(.*?)</item>', body, re.S):
            part = lambda t: re.sub(r'<!\[CDATA\[|\]\]>', '', (re.search(f'<{t}>(.*?)</{t}>', item, re.S) or ['', ''])[1])
            links.append((html.unescape(part('link').strip()), html.unescape(part('title'))))
    else:
        parser = Links()
        parser.feed(body)
        links = parser.found
    return [(urljoin(base, h.strip()), ' '.join(t.split())) for h, t in links]


def scan(source, body):
    found = {}
    for url, title in read_links(body, source['url']):
        k = key(url)
        if url.startswith('http') and k != key(source['url']) and re.search(source['match'], k):
            if not title or re.match(r'(read|view|learn|download|open)\b', title, re.I) and len(title) < 30:
                title = k.split('/')[-1].replace('-', ' ')  # a bare "Read system card" button says nothing
            if k not in found or len(title) > len(found[k]['title']):
                found[k] = {'url': url.split('#')[0], 'title': title[:160], 'source': source['name']}
    return found


def fetch(url):
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (compatible; safety-report-watch/1.0)'})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode('utf-8', 'replace')


def collect(sources, get=fetch):
    found, broken = {}, []
    for s in sources:
        try:
            got = scan(s, get(s['url']))
            if not got:
                raise ValueError('page loaded but no report links were found')
            print(f"ok      {len(got):4}  {s['name']}")
            for k, v in got.items():
                found.setdefault(k, v)
        except Exception as e:
            broken.append(f"{s['name']}: {str(e)[:150]}")
            print(f"BROKEN        {broken[-1]}")
    return found, broken


def github(method, path, data=None):
    req = urllib.request.Request(
        f"https://api.github.com/repos/{os.environ['GITHUB_REPOSITORY']}{path}", method=method,
        data=json.dumps(data).encode() if data else None,
        headers={'Authorization': f"Bearer {os.environ['GITHUB_TOKEN']}", 'Accept': 'application/vnd.github+json'})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def pages(path):
    n = 1
    while batch := github('GET', f"{path}{'&' if '?' in path else '?'}per_page=100&page={n}"):
        yield from batch
        n += 1


def plain(text):
    """Page titles are written by strangers: keep them from acting as Markdown or pinging people."""
    return re.sub(r'[\[\]<>@`*_|#\\]', ' ', text).strip()


def message(new):
    lines = []
    for name in dict.fromkeys(v['source'] for v in new.values()):
        lines.append(f'\n**{name}**\n')
        lines += [f"- [ ] {plain(v['title']) or 'Untitled'}: <{v['url']}>" for v in new.values() if v['source'] == name]
    return '\n'.join(lines).strip()


def posted_keys(number):
    """The inbox is the memory: only our own comments count, since anyone can comment."""
    return {key(u) for c in pages(f'/issues/{number}/comments') if c['user']['login'] == BOT
            for u in re.findall(r'<(https?://[^>\s]+)>', c['body'])}


def post(new):
    issue = next((i for i in pages(f'/issues?state=all&creator={BOT.replace("[", "%5B").replace("]", "%5D")}')
                  if i['title'] == INBOX), None)
    if not issue:
        issue = github('POST', '/issues', {'title': INBOX, 'body':
            'A daily check adds links here when a lab or evaluator lists something new. '
            'Nothing goes on the website until its claims are checked against the report.'})
    seen = posted_keys(issue['number'])
    new = {k: v for k, v in new.items() if k not in seen}
    items = list(new.items())
    for i in range(0, len(items), 100):
        github('POST', f"/issues/{issue['number']}/comments", {'body': message(dict(items[i:i + 100]))})
    print(f'posted {len(new)} new links to issue {issue["number"]}')


def main(args):
    found, broken = collect(json.loads((HERE / 'sources.json').read_text()))
    known = set(json.loads(KNOWN.read_text())) if KNOWN.exists() else set()
    if '--baseline' in args:
        KNOWN.write_text(json.dumps(sorted(known | set(found)), indent=0) + '\n')
        print(f'{len(known | set(found))} links saved as known')
        return 0
    new = {k: v for k, v in found.items() if k not in known}
    print(f'\n{len(found)} links found, {len(new)} new\n{message(new)}')
    if '--post' in args and new:
        post(new)
    return 1 if broken else 0  # a failed run makes GitHub email the owner


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
