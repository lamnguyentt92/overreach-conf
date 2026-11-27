"""Static extractor tests on synthetic sources (no network)."""
import io, sys, tarfile, zipfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import extract as X

def names(text, path="f"):
    return {t["name"]: t["description"] for t in X.find_tools(text, path)}

def test_js_ts_patterns():
    src = '''server.tool("list_issue_links", "List links of an issue", {a: z.string()}, async () => {});
    server.registerTool("get_page_children", { title: "x", description: "Children of a page", inputSchema: {} });
    const tools = [{ name: "search_docs", description: "Search docs", inputSchema: {type: "object"} }];
    const notATool = { name: "config", description: "not a tool" };
    mcp.addTool({ name: "add_comment", description: "Add a comment", parameters: z.object({}) });'''
    n = names(src)
    assert n["list_issue_links"] == "List links of an issue"
    assert n["get_page_children"] == "Children of a page"
    assert n["search_docs"] == "Search docs" and n["add_comment"] == "Add a comment"
    assert "config" not in n                              # name/description pair without a schema is ignored

def test_python_go_rust_java_cs_patterns():
    py = '@mcp.tool()\nasync def get_blocked_by(issue: str) -> str:\n    """Issues that block this one."""\n    pass\n' \
         '@server.tool(name="list_children", description="Child pages")\ndef lc():\n    pass\n' \
         'types.Tool(name="read_page", description="Read a page", inputSchema={})\n'
    n = names(py)
    assert n["get_blocked_by"] == "Issues that block this one." and n["list_children"] == "Child pages"
    assert n["read_page"] == "Read a page"
    go = 'mcp.NewTool("list_dependencies", mcp.WithDescription("Dependencies of an issue"), mcp.WithString("id"))'
    assert names(go)["list_dependencies"] == "Dependencies of an issue"
    rs = '#[tool(description = "Linked items")]\n    async fn linked_items(&self) -> String {'
    assert names(rs)["linked_items"] == "Linked items"
    java = 'new McpSchema.Tool("get_subtasks", "Subtasks of a task", schema)'
    assert names(java)["get_subtasks"] == "Subtasks of a task"
    cs = '[McpServerTool(Name = "get_members"), Description("Members of a channel")]\n public static string GetMembers('
    assert names(cs)["get_members"] == "Members of a channel"

def _tar(members):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        for name, data, kind in members:
            ti = tarfile.TarInfo(name)
            if kind == "file":
                ti.size = len(data); tf.addfile(ti, io.BytesIO(data))
            else:
                ti.type = tarfile.SYMTYPE; ti.linkname = "/etc/passwd"; tf.addfile(ti)
    return buf.getvalue()

def test_safe_untar_blocks_links_and_traversal(tmp_path):
    data = _tar([("package/index.js", b"server.tool('a','b')", "file"), ("../evil.js", b"x", "file"),
                 ("/abs.js", b"x", "file"), ("package/link", b"", "symlink")])
    n = X.safe_untar(data, tmp_path)
    assert n == 1 and (tmp_path / "package/index.js").exists()
    assert not (tmp_path.parent / "evil.js").exists() and not (tmp_path / "package/link").exists()

def test_safe_unzip_blocks_traversal(tmp_path):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("pkg/mod.py", "x"); zf.writestr("../evil.py", "x")
    assert X.safe_unzip(buf.getvalue(), tmp_path) == 1 and not (tmp_path.parent / "evil.py").exists()

def test_split_repo_monorepo_subpath():
    assert X.split_repo("https://github.com/o/r") == ("https://github.com/o/r.git", "")
    assert X.split_repo("https://github.com/o/r.git") == ("https://github.com/o/r.git", "")
    assert X.split_repo("https://github.com/o/r/tree/main/src/gitlab") == ("https://github.com/o/r.git", "src/gitlab")

def test_scan_skips_tests_and_dts(tmp_path):
    (tmp_path / "src").mkdir(); (tmp_path / "tests").mkdir()
    (tmp_path / "src/a.ts").write_text('server.tool("real_tool", "x", {})')
    (tmp_path / "tests/t.ts").write_text('server.tool("fake_tool", "x", {})')
    (tmp_path / "src/types.d.ts").write_text('server.tool("decl_tool", "x", {})')
    tools, n = X.scan(tmp_path)
    assert [t["name"] for t in tools] == ["real_tool"]


def test_json_declarations_and_class_fields(tmp_path):
    import json as _j
    (tmp_path / "tools.json").write_text(_j.dumps([{"name": "gitlab_list_projects", "description": "List projects", "inputSchema": {}}]))
    (tmp_path / "manifest.json").write_text(_j.dumps({"name": "bundle", "tools": [{"name": "get_children", "description": "Child pages"}]}))
    (tmp_path / "package.json").write_text(_j.dumps([{"name": "not_a_tool", "description": "x"}]))
    (tmp_path / "q.js").write_text('class QueryTool extends BaseTool { constructor(){ super(); this.name = "run_query"; this.description = "Run a read-only query"; } }')
    tools, n = X.scan(tmp_path)
    got = {t["name"]: t["pattern"] for t in tools}
    assert got == {"gitlab_list_projects": "json.tools", "get_children": "json.tools", "run_query": "js.class-fields"}
