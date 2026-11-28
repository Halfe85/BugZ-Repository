"""Exercise Otaku's actual preference method without starting Kodi playback."""
import ast
from pathlib import Path
import types
import unittest
from unittest.mock import Mock
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / '_local/source/plugin.video.otaku/resources/lib/ui/player.py'
if SOURCE.exists():
    PLAYER_SOURCE = SOURCE.read_text()
else:
    with zipfile.ZipFile(ROOT / 'kodi/plugin.video.otaku/plugin.video.otaku-5.3.3+bugz.4.zip') as archive:
        PLAYER_SOURCE = archive.read('plugin.video.otaku/resources/lib/ui/player.py').decode()


class StreamPreferenceTests(unittest.TestCase):
    def setUp(self):
        self.settings = {}
        self.properties = {
            'audiostreams': [{'index': 0, 'language': 'jpn'}],
            'currentaudiostream': {'index': 0, 'language': 'jpn'},
            'subtitles': [{'index': 3, 'language': 'eng'}],
            'currentsubtitle': {'index': 3},
        }
        self.control = types.SimpleNamespace(
            getBool=lambda key: self.settings.get(key, False),
            getSetting=lambda key: '',
            jsonrpc=Mock(side_effect=lambda query: {'result': self.properties}), log=Mock())
        tree = ast.parse(PLAYER_SOURCE)
        cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'WatchlistPlayer')
        method = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == 'setup_audio_and_subtitles')
        namespace = {'control': self.control}
        exec(compile(ast.Module(body=[method], type_ignores=[]), str(SOURCE), 'exec'), namespace)
        self.setup_streams = namespace[method.name]
        self.player = types.SimpleNamespace(
            preferred_audio=0, preferred_subtitle_setting=1, preferred_subtitle_type=0,
            preferred_subtitle_keyword=0, setAudioStream=Mock(), setSubtitleStream=Mock(),
            showSubtitles=Mock())

    def test_active_first_audio_and_subtitle_are_not_reopened(self):
        self.setup_streams(self.player)
        self.player.setAudioStream.assert_not_called()
        self.player.setSubtitleStream.assert_not_called()
        self.player.showSubtitles.assert_called_once_with(True)

    def test_switches_to_preferred_language_using_kodi_indices(self):
        self.properties['audiostreams'] = [{'index': 0, 'language': 'en'}, {'index': 2, 'language': 'ja-JP'}]
        self.properties['currentaudiostream'] = {'index': 0, 'language': 'en'}
        self.properties['currentsubtitle'] = {'index': 0}
        self.setup_streams(self.player)
        self.player.setAudioStream.assert_called_once_with(2)
        self.player.setSubtitleStream.assert_called_once_with(3)

    def test_empty_stream_lists_and_rpc_error_are_safe(self):
        for properties in ({}, {'audiostreams': [], 'subtitles': []}):
            self.properties = properties
            self.setup_streams(self.player)
        self.control.jsonrpc.side_effect = lambda query: {'error': {'code': -32100}}
        self.setup_streams(self.player)
        self.player.setAudioStream.assert_not_called()
        self.player.setSubtitleStream.assert_not_called()

    def test_missing_subtitle_flags_and_names_are_safe(self):
        self.settings.update({'general.subtitles.type': True, 'general.subtitles.keyword': True})
        self.player.preferred_subtitle_keyword = 2
        self.properties['currentsubtitle'] = {}
        self.setup_streams(self.player)
        self.player.setSubtitleStream.assert_called_once_with(3)

    def test_english_only_source_obeys_dub_subtitle_preference(self):
        self.properties['audiostreams'] = [{'index': 0, 'language': 'eng'}]
        self.properties['currentaudiostream'] = self.properties['audiostreams'][0]
        self.setup_streams(self.player)
        self.player.showSubtitles.assert_called_with(False)
        self.settings['general.dubsubtitles'] = True
        self.setup_streams(self.player)
        self.player.showSubtitles.assert_called_with(True)

    def test_no_subtitles_does_not_select_stream_zero(self):
        self.properties['subtitles'] = []
        self.setup_streams(self.player)
        self.player.setSubtitleStream.assert_not_called()
        self.player.showSubtitles.assert_called_once_with(False)

    def test_subtitles_disabled_does_not_switch_track(self):
        self.player.preferred_subtitle_setting = 0
        self.properties['currentsubtitle'] = {}
        self.setup_streams(self.player)
        self.player.setSubtitleStream.assert_not_called()
        self.player.showSubtitles.assert_called_once_with(False)

    def test_kodi_language_preferences_are_preserved(self):
        self.settings['general.kodi_language'] = True
        self.setup_streams(self.player)
        self.control.jsonrpc.assert_not_called()
        self.player.setAudioStream.assert_not_called()
        self.player.setSubtitleStream.assert_not_called()
        self.player.showSubtitles.assert_not_called()


if __name__ == '__main__':
    unittest.main()
