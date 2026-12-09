from copy import deepcopy
import unittest

from matcher import classify


def movie(n, path, title='Example', year=2008, **ids):
    return {'id': n, 'path': path, 'title': title, 'year': year, 'uniqueid': ids}


class MatchingContract(unittest.TestCase):
    def test_same_path_is_not_two_copies(self):
        a = movie(12, 'file-a', imdb='tt001')
        b = movie(3, 'file-a', imdb='tt001')
        result = classify([a,b])
        self.assertEqual(result['same_path'], [(3,12)])
        self.assertEqual(result['same_title_id'], [])
        self.assertEqual(result['title_year_hint'], [])

    def test_typed_ids_keep_different_providers_separate(self):
        result = classify([movie(3, 'a', 'One', imdb='123'),
                           movie(9, 'b', 'Two', tmdb='123')])
        self.assertEqual(result['same_title_id'], [])

    def test_conflicting_known_ids_reject_strong_and_weak_candidates(self):
        result = classify([movie(2, 'a', imdb='tt001', tmdb='1'),
                           movie(1, 'b', imdb='tt001', tmdb='2')])
        self.assertEqual(result['same_title_id'], [])
        self.assertEqual(result['title_year_hint'], [])

    def test_case_and_space_title_normalization_with_partial_metadata(self):
        result = classify([movie(2, 'file-A', '  Straße   MOVIE '),
                           movie(1, 'file-a', 'STRASSE movie', imdb='tt01')])
        self.assertEqual(result['same_path'], [])
        self.assertEqual(result['title_year_hint'], [(1,2)])

    def test_no_transitive_join_and_input_unchanged(self):
        movies = [movie(1,'a','A',imdb='tt01'),
                  movie(3,'c','C',tmdb='7'),
                  movie(2,'b','B',imdb='tt01',tmdb='7')]
        original = deepcopy(movies)
        self.assertEqual(classify(movies)['same_title_id'], [(1,2),(2,3)])
        self.assertEqual(classify(reversed(movies)), classify(original))
        self.assertEqual(movies,original)

    def test_invalid_year_and_blank_id_do_not_create_a_group(self):
        result = classify([movie(1, 'a', year=True, imdb=' '),
                           movie(2, 'b', year=True, imdb=' ')])
        self.assertEqual(result['same_title_id'], [])
        self.assertEqual(result['title_year_hint'], [])

    def test_stronger_identical_group_suppresses_title_hint(self):
        result = classify([movie(2,'a',tmdb='10'),movie(1,'b',tmdb='10')])
        self.assertEqual(result['same_title_id'], [(1,2)])
        self.assertEqual(result['title_year_hint'], [])

    def test_shared_row_can_coexist_with_a_second_physical_path(self):
        result = classify([movie(1, 'a', tmdb='10'), movie(2, 'a', tmdb='10'),
                           movie(3, 'b', tmdb='10')])
        self.assertEqual(result['same_path'], [(1,2)])
        self.assertEqual(result['same_title_id'], [(1,2,3)])

    def test_large_catalog_keeps_candidate_counts(self):
        movies = [movie(i, f'file-{i}', f'Movie {i//2}', tmdb=str(i//2))
                  for i in range(10000)]
        result = classify(movies)
        self.assertEqual(len(result['same_title_id']), 5000)
        self.assertEqual(result['same_path'], [])
        self.assertEqual(result['title_year_hint'], [])

    def test_same_folder_old_and_new_transfers_ignore_poster(self):
        old = movie(1,"Classics/Old tape.avi","Original Title",tmdb="50")
        new = movie(2,"Classics/New transfer.mkv","Remastered Title",tmdb="50")
        old["art"] = {"poster": "archive-cover.jpg"}
        new["art"] = {"poster": "restored-cover.jpg"}
        result = classify([old,new])
        self.assertEqual(result["same_title_id"],[(1,2)])
        self.assertEqual(result["same_path"],[])
