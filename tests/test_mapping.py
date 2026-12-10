import importlib.util
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location('map_channels', Path(__file__).parents[1] / 'tools/map_channels.py')
mapping = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mapping)


class MappingTests(unittest.TestCase):
    def test_full_width_and_whitespace_are_normalized(self):
        channels = [{'Id': '00000000-0000-0000-0000-000000000001', 'Name': 'ＮＨＫ　ＢＳ'}]
        services = [{'id': 400101, 'type': 1, 'name': 'NHK BS'}]
        matched, unresolved = mapping.match_channels(channels, services)
        self.assertEqual(matched, [{'ItemId': '00000000000000000000000000000001', 'ServiceId': 400101}])
        self.assertEqual(unresolved, [])

    def test_duplicate_and_missing_names_are_not_guessed(self):
        channels = [{'Id': 'one', 'Name': 'Same'}, {'Id': 'two', 'Name': 'Missing'}]
        services = [{'id': 1, 'type': 1, 'name': 'Same'}, {'id': 2, 'type': 1, 'name': 'Ｓａｍｅ'}]
        matched, unresolved = mapping.match_channels(channels, services)
        self.assertEqual(matched, [])
        self.assertEqual(unresolved[0]['candidate_service_ids'], [1, 2])
        self.assertEqual(unresolved[1]['candidate_service_ids'], [])

    def test_one_seg_is_not_matched_as_main_tv(self):
        matched, _ = mapping.match_channels([{'Id': 'one', 'Name': 'Station'}],
                                           [{'id': 1, 'type': 192, 'name': 'Station'}])
        self.assertEqual(matched, [])
