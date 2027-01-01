import unittest
from unittest import mock
import check

SRC = {'name': 'Lab', 'url': 'https://www.lab.org/blog', 'match': r'^lab\.org/blog/[^/]+$'}


class Test(unittest.TestCase):
    def test_same_page_has_one_key(self):
        for u in ['http://lab.org/blog/a', 'https://www.lab.org/blog/a/', 'https://lab.org/blog/a/index.html?x=1#top']:
            self.assertEqual(check.key(u), 'lab.org/blog/a')

    def test_keeps_reports_and_drops_other_links(self):
        got = check.scan(SRC, '<a href="/blog/a"><b>Report</b> A</a><a href="/about">About</a><a href="/blog">Blog</a><a href="#">x</a>')
        self.assertEqual(list(got), ['lab.org/blog/a'])
        self.assertEqual(got['lab.org/blog/a']['title'], 'Report A')

    def test_button_text_becomes_a_name(self):
        got = check.scan(SRC, '<a href="/blog/big-model-card">Read system card</a>')
        self.assertEqual(got['lab.org/blog/big-model-card']['title'], 'big model card')

    def test_reads_rss(self):
        feed = '<?xml version="1.0"?><rss><item><title><![CDATA[A &amp; B]]></title><link>https://lab.org/blog/a</link></item></rss>'
        self.assertEqual(check.scan(SRC, feed)['lab.org/blog/a']['title'], 'A & B')

    def test_empty_page_and_error_are_reported_not_hidden(self):
        def down(url):
            raise OSError('403')
        for get in (lambda u: '<html></html>', down):
            self.assertEqual(len(check.collect([SRC], get)[1]), 1)

    def test_titles_cannot_ping_or_format(self):
        text = check.message({'k': {'url': 'https://lab.org/blog/a', 'title': '@someone [x](http://bad)', 'source': 'Lab'}})
        self.assertNotIn('@', text)
        self.assertNotIn('[x]', text)

    def test_posts_only_what_the_bot_has_not_posted(self):
        calls = []

        def api(method, path, data=None):
            if method == 'POST':
                calls.append(data['body'])
                return {}
            if 'page=1' not in path.split('per_page=100&')[1]:
                return []
            if '/comments' in path:
                return [{'user': {'login': check.BOT}, 'body': '- [ ] A: <https://www.lab.org/blog/a>'},
                        {'user': {'login': 'stranger'}, 'body': '<https://lab.org/blog/b>'}]
            return [{'title': check.INBOX, 'number': 7}]
        new = {f'lab.org/blog/{x}': {'url': f'https://lab.org/blog/{x}', 'title': x, 'source': 'Lab'} for x in 'ab'}
        with mock.patch.object(check, 'github', api):
            check.post(new)
        self.assertEqual(len(calls), 1)
        self.assertIn('blog/b', calls[0])
        self.assertNotIn('blog/a', calls[0])


if __name__ == '__main__':
    unittest.main()
