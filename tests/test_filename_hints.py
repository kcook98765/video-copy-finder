import unittest
from filename_hints import find_hints


def paths(*files):
    return [(f,i+100) for i,f in enumerate(files)]


class FilenameHints(unittest.TestCase):
    def test_old_and_new_transfers_different_genre_folders(self):
        files = paths('/Action/The Long Road (1997) [VHS Transfer].avi',
                      '/Classics/The.Long.Road.1997.1080p.x265.mkv')
        g, = find_hints(files, [])
        self.assertEqual((g['title'],g['year'],set(g['files'])), ('the long road',1997,set(files)))

    def test_missing_year_is_weak_and_single_word_without_year_skipped(self):
        result=find_hints(paths('/a/Long Road VHS.avi','/b/Long Road (1997).mkv',
                                '/a/Heat.avi','/b/Heat 4k.mkv'),[])
        self.assertEqual([(g['title'],g['year']) for g in result],[('long road',None)])

    def test_conflicting_remakes_do_not_attach_yearless_file(self):
        result=find_hints(paths('Long Road 1962.avi','Long Road 2002.mkv',
                                'Long Road vhs.avi','Long Road 2002 1080p.mkv'),[])
        self.assertEqual([(g['year'],len(g['files'])) for g in result],[(2002,2)])

    def test_sequels_episodes_generic_names_are_not_grouped(self):
        result=find_hints(paths('Long Road 2 1997.avi','Long Road 1997.mkv',
                                '/a/Long Road S01E01.avi','/b/Long Road S01E01.mkv',
                                '/a/video 1997.avi','/b/video 1997.mkv'),[])
        self.assertEqual(result,[])

    def test_verified_only_not_repeated_but_third_reencode_stays_reviewable(self):
        x=paths('Long Road 1997.avi','Long Road 1997 720p.mkv')
        verified=[{'paths':[p for p,_ in x]}]
        self.assertEqual(find_hints(x,verified),[])
        y=x+paths('Long Road 1997 1080p.mkv')
        self.assertEqual(len(find_hints(y,verified)[0]['files']),3)

    def test_alternate_cuts_can_be_reviewed_and_multipart_excluded(self):
        x=paths('Long Road 1997 [Directors Cut].mkv','Long Road 1997 [Theatrical Cut].avi',
                '/a/Long Road 1997 CD1.avi','/b/Long Road 1997 CD1.mkv')
        g,=find_hints(x,[])
        self.assertEqual(len(g['files']),2)

    def test_same_path_is_not_itself_a_hint(self):
        self.assertEqual(find_hints([('Long Road 1997.mkv',3)]*2,[]),[])

    def test_unknown_release_suffix_is_not_silently_stripped(self):
        result=find_hints(paths("The.Long.Road.1997.1080p.BluRay.x264-UNKNOWN.mkv",
                                "The.Long.Road.1997.x264.mkv"),[])
        self.assertEqual(result,[])
