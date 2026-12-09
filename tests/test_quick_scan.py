import unittest
from quick_scan import read_movies


class QuickScan(unittest.TestCase):
    def test_paginated_rpc_is_read_only_and_redacts_credentials(self):
        requests=[]
        def rpc(method,params):
            s=params['limits']['start']; requests.append((method,s))
            return {'movies':[{'movieid':s+1,'title':'Film','file':f'smb://u:secret@nas/share/{s}.mkv'}],
                    'limits':{'start':s,'end':s+1,'total':2}}
        records=read_movies(rpc,page_size=1)
        self.assertEqual(requests,[('VideoLibrary.GetMovies',0),('VideoLibrary.GetMovies',1)])
        self.assertEqual(records[0]['display_path'],'smb://nas/share/0.mkv')
        self.assertNotIn('secret', repr(records))
        self.assertNotEqual(records[0]['path'],records[1]['path'])

    def test_empty_default_movie_list(self):
        self.assertEqual(read_movies(lambda *_:{'limits':{'start':0,'end':0,'total':0}}), [])

    def test_stalled_and_repeated_pages_fail_closed(self):
        with self.assertRaises(RuntimeError):
            read_movies(lambda *_:{'limits':{'start':0,'end':0,'total':2}})
        def rpc(_,params):
            i=params['limits']['start']
            return {'movies':[{'movieid':1}], 'limits':{'start':i,'end':i+1,'total':2}}
        with self.assertRaises(RuntimeError):
            read_movies(rpc,page_size=1)

    def test_cancel_before_rpc(self):
        with self.assertRaises(InterruptedError):
            read_movies(lambda *_: self.fail('RPC ran after cancel'), cancelled=lambda:True)

    def test_composite_kodi_path_cannot_leak_network_credentials(self):
        result=read_movies(lambda *_:{'movies':[{'movieid':1,'file':'stack://smb://u:p@nas/a'}],
                                     'limits':{'start':0,'end':1,'total':1}})
        self.assertEqual(result[0]['display_path'],'[non-file Kodi path]')
        self.assertNotIn('u:p@',repr(result))
