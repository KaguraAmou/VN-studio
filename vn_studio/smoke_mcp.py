"""Exercise the MCP tools in a real stdio child with synthetic fixtures."""
import asyncio
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from mcp_activity import READ_TOOLS, WRITE_TOOLS, activity_db, recent_activity
from storage import Project, load, save


async def run(root):
    root = Path(root)
    project_dir = root / 'projects'
    project_dir.mkdir()
    path = project_dir / 'story.json'
    project = Project(title='Smoke')
    start = project.new_chapter('Start')
    end = project.new_chapter('End')
    save(project, path)
    outside = root / 'outside.json'
    save(Project(title='Outside'), outside)
    image = root / 'rain.png'
    image.touch()
    sound = root / 'rain.ogg'
    sound.touch()
    params = StdioServerParameters(
        command=sys.executable,
        env={"VNSTUDIO_ACTIVITY_DB": str(activity_db())},
        args=[str(Path(__file__).with_name('vnstudio_mcp.py')), '--project-root', str(project_dir)],
    )
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            assert {tool.name for tool in tools.tools} == set(READ_TOOLS) | set(WRITE_TOOLS)
            assert len(tools.tools) == 10

            async def tool(name, *, error=False, **args):
                result = await session.call_tool(name, args)
                assert result.isError is error, (name, result)
                return result.structuredContent

            assert [item['title'] for item in (await tool('list_projects'))['projects']] == ['Smoke']
            await tool('get_project', path=str(outside), error=True)
            address = {'path': str(path)}
            summary = await tool('get_project', **address)
            assert 'content' not in summary['chapters'][0]
            revision = summary['revision']

            async def update(name, **args):
                nonlocal revision
                result = await tool(name, **address, revision=revision, **args)
                revision = result['revision']
                return result

            initial_revision = revision
            created = await update('create_chapter', title='Branch', text='Draft', parent_id=start.id)
            branch = created['chapter_id']
            await update('write_chapter', chapter_id=branch, text='Next line')
            await tool('write_chapter', **address, revision=initial_revision, chapter_id=branch, text='Stale', error=True)
            await update('write_chapter', chapter_id=branch, mode='replace_text', old_text='Draft', text='Edited')
            await tool('import_materials', **address, revision=revision, error=True,
                       files=[{'file': str(image), 'kind': 'bg'}, {'file': str(image), 'kind': 'sfx'}])
            assert not load(path).materials['bg']
            result = await update('import_materials', files=[{'file': str(image), 'kind': 'bg'},
                                                              {'file': str(sound), 'kind': 'sfx'}])
            assert [item['markup'] for item in result['imported']] == ['[bg:rain]', '[sfx:rain]']
            await update('write_chapter', chapter_id=branch, text=result['imported'][0]['markup'])
            outline = await update('edit_outline', title='Prompt', text='Reveal the clue', chapter_id=branch)
            await update('edit_outline', entry_id=outline['entry']['id'], text='Hide the clue')
            await update('move_chapter', chapter_id=branch, parent_id=end.id)
            await tool('move_chapter', **address, revision=revision, chapter_id=end.id, parent_id=branch, error=True)
            link = await update('connect_chapters', from_id=start.id, to_id=branch)
            await tool('connect_chapters', **address, revision=revision, from_id=start.id, to_id=branch, error=True)
            await update('disconnect_chapters', link_id=link['link']['id'])
            chapter = await tool('read_chapter', **address, chapter_id=branch)
            assert chapter['chapter']['content'] == 'Edited\nNext line\n[bg:rain]'
            assert chapter['chapter']['parent'] == end.id
            assert chapter['outline'][0]['text'] == 'Hide the clue'
            assert not load(path).links
            assert load(str(path) + '.bak').links

            events = recent_activity(path)
            assert [event.tool for event in reversed(events)] == [
                'create_chapter', 'write_chapter', 'write_chapter', 'import_materials',
                'write_chapter', 'edit_outline', 'edit_outline', 'move_chapter',
                'connect_chapters', 'disconnect_chapters',
            ]
            assert [event.chapter_id for event in events if event.tool == 'write_chapter'] == [branch] * 3
            assert next(event for event in events if event.tool == 'import_materials').count == 2
            assert not recent_activity(outside)
            activity = activity_db().read_bytes()
            for private_text in ('Hide the clue', 'Next line', str(path), str(sound)):
                assert private_text.encode() not in activity


if __name__ == '__main__':
    with TemporaryDirectory() as directory, patch.dict(os.environ, {
        'VNSTUDIO_ACTIVITY_DB': str(Path(directory) / '本机活动 #1.sqlite3'),
    }):
        asyncio.run(run(directory))
    print('MCP SMOKE OK: discovery, script, assets, outline, canvas, activity and conflicts')
