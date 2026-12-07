import pytest

from renpy_export import compile_script
from storage import Project, route_demo_project
from story import Playthrough, Story, parse_script


def test_parser_distinguishes_narration_and_speaker():
    beats = parse_script('标题：雨夜\n林晚：你好\n「路人」:「」\n旁白中提到 [choice]\n[bg: ]', ['林晚'])
    assert [(b.line, b.kind, b.speaker, b.text) for b in beats] == [
        (1, 'say', '', '标题：雨夜'), (2, 'say', '林晚', '你好'),
        (3, 'say', '路人', ''), (4, 'say', '', '旁白中提到 [choice]'),
        (5, 'invalid', '', '[bg: ]'),
    ]


def test_preview_and_export_share_routes(tmp_path):
    project = route_demo_project()
    entry, fork, roof, classroom, ending = project.chapters
    story = Story(project)
    assert not story.diagnostics(entry.id)
    assert story.scenes[fork.id].options == (roof.id, classroom.id)
    for option in (roof, classroom):
        run = Playthrough(story, entry.id)
        while run.beat.kind != 'choice':
            run.advance()
        run.advance(option.id)
        assert run.chapter_id == option.id
        run.back()
        assert run.beat.kind == 'choice'
        run.advance(option.id)
        while run.beat:
            run.advance()
        assert run.chapter_id == ending.id
    script, desc = compile_script(project, [fork.id], tmp_path, standalone=False, follow_links=True)
    assert 'label vnstudio_entry:' in script and 'label start:' not in script
    assert '4 个章节' in desc
    assert '两条路最终把我带回了鸟居。' in script
    assert entry.title not in script


def test_choice_combines_structure_and_flow_and_reports_invalid_branches():
    project = Project()
    a = project.new_chapter('起点')
    b = project.new_chapter('子章节', a.id)
    c = project.new_chapter('外部章节')
    project.add_link(a.id, b.id)
    project.add_link(a.id, c.id)
    assert any('多条出线' in issue.message for issue in Story(project).diagnostics())
    a.content = '开场\n[choice]\n写在选项后的内容'
    assert any('章节最后' in issue.message for issue in Story(project).diagnostics())
    a.content = '[choice]'
    assert Story(project).scenes[a.id].options == (b.id, c.id)
    project.use_canvas_flow = False
    assert Story(project).scenes[a.id].options == (b.id,)


def test_silent_cycle_blocks_export_but_interactive_cycle_is_allowed(tmp_path):
    project = Project()
    a = project.new_chapter('A')
    b = project.new_chapter('B')
    project.add_link(a.id, b.id)
    project.add_link(b.id, a.id)
    with pytest.raises(ValueError, match='自动跳转循环'):
        compile_script(project, [a.id, b.id], tmp_path)
    b.content = '有对白，等待继续'
    assert 'narrator' in compile_script(project, [a.id, b.id], tmp_path)[0]


def test_renpy_preserves_literal_text_and_only_uses_in_game_assets(tmp_path):
    game = tmp_path / 'game'
    game.mkdir()
    image = game / 'room 01.png'
    image.touch()
    outside = tmp_path / 'outside.wav'
    outside.touch()
    project = Project()
    chapter = project.new_chapter('标题\n标签字符')
    chapter.content = r'她说：「C:\目录 100% "quote" [name] {b} 〖字〗」' + '\n[bg:室内]\n[bgm:外部]'
    project.set_material_file('bg', '室内', str(image))
    project.set_material_file('bgm', '外部', str(outside))
    text, desc = compile_script(project, [chapter.id], game)
    assert 'label start:' in text and '    # 标签字符' in text
    assert r'C:\\目录 100\% \"quote\" [[name] {{b} 〖〖字〗' in text
    assert 'scene expression "room 01.png"' in text
    assert '# 素材待接入 [bgm:外部]' in text and '1 项素材' in desc
