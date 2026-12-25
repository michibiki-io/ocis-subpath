import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from patcher import (
    PatcherError,
    build_runtime_config,
    normalize_subpath,
    patch_assets,
    inject_favicon_link,
    patch_drawio_complex_extension,
    patch_graph_drive_server_url,
    patch_markdown_image_sources,
    patch_signed_url_hash_path,
    patch_webdav_remote_base_path,
)


HTML_INDEX = """<!doctype html>
<html>
  <head>
    <meta charset="utf-8">
    <title>ownCloud</title>
  </head>
  <body>
    <script type="module" src="./js/index.mjs"></script>
  </body>
</html>
"""

HTML_CALLBACK = """<!doctype html>
<html>
  <head>
    <title>Callback</title>
  </head>
  <body>
    <script>
      window.onload = function () {
        const base = document.querySelector('base')
        const path = base ? new URL(base.href).pathname.split('/') : [...window.location.pathname.split('/').slice(0, -1), 'index.html#']
        const url = new URL([...path, 'web-oidc-callback'].filter(Boolean).join('/'), window.location.origin)
        window.location.href = url.href + window.location.search
      }
    </script>
  </body>
</html>
"""

HTML_SILENT_REDIRECT = """<!doctype html>
<html>
  <head>
    <title>Silent Redirect</title>
  </head>
  <body>
    <script>
      window.onload = function () {
        const base = document.querySelector('base')
        const path = base ? new URL(base.href).pathname.split('/') : [...window.location.pathname.split('/').slice(0, -1), 'index.html#']
        const url = new URL([...path, 'web-oidc-silent-redirect'].filter(Boolean).join('/'), window.location.origin)
        window.location.href = url.href + window.location.search
      }
    </script>
  </body>
</html>
"""


class PatcherTests(unittest.TestCase):
    def make_dist(self, root: Path) -> Path:
        src = root / "src"
        (src / "js").mkdir(parents=True)
        (src / "themes" / "owncloud").mkdir(parents=True)
        (src / "js" / "index.mjs").write_text(
            'fetch("/config.json"); import("/js/chunks/demo.mjs");'
            'const fileExtensions={complex:["tar.bz2","tar.gz","tar.xz"]};'
            'async signUrl({url:e,username:n,publicToken:r,publicLinkPassword:s}){'
            'const o=new URL(e);'
            'o.searchParams.set("OC-Credential",n),o.searchParams.set("OC-Date",new Date().toISOString()),'
            'o.searchParams.set("OC-Expires",this.TTL.toString()),o.searchParams.set("OC-Verb","GET");'
            'const i=await this.createHashedKey(o.toString(),r,s);'
            'return o.searchParams.set("OC-Algo",`PBKDF2/${this.ITERATION_COUNT}-SHA512`),'
            'o.searchParams.set("OC-Signature",i),o.toString()}'
            'Bx=async(t,e)=>{const n=s=>{const o=decodeURIComponent(s),i=un.normalize(un.join(e,"dav"));'
            'return s?.startsWith(i)?de(o.replace(i,""),{leadingSlash:!0,trailingSlash:!1}):o};'
            "return(await lm(t)).multistatus.response.map(({href:s,propstat:o})=>({}))};",
            encoding="utf-8",
        )
        (src / "js" / "text-editor.mjs").write_text(
            'const TK=Oe({__name:"TextEditor",props:{applicationConfig:{},currentContent:{},'
            'markdownMode:{type:Boolean,default:!1},isReadOnly:{type:Boolean,default:!1},'
            'resource:{},autoFocus:{type:Boolean,default:!0}},emits:["update:currentContent"],'
            'setup(t){return eI({markdownItConfig(s){s.renderer.rules.link_open=function(l,u,c,d,p){'
            'const f=l[u];return f.attrGet("href")&&(f.attrSet("target","_blank"),'
            'f.attrSet("rel","noopener noreferrer")),p.renderToken(l,u,c)}}}),()=>{}}});',
            encoding="utf-8",
        )
        (src / "index.html").write_text(HTML_INDEX, encoding="utf-8")
        (src / "index.html.gz").write_text("stale", encoding="utf-8")
        (src / "oidc-callback.html").write_text(HTML_CALLBACK, encoding="utf-8")
        (src / "oidc-silent-redirect.html").write_text(HTML_SILENT_REDIRECT, encoding="utf-8")
        (src / "themes" / "owncloud" / "theme.json").write_text("{}", encoding="utf-8")
        return src

    def test_normalize_subpath(self):
        self.assertEqual(normalize_subpath(""), "/")
        self.assertEqual(normalize_subpath("/"), "/")
        self.assertEqual(normalize_subpath("/ocis/"), "/ocis")
        self.assertEqual(normalize_subpath("/foo//bar/"), "/foo/bar")
        with self.assertRaises(PatcherError):
            normalize_subpath("ocis")
        with self.assertRaises(PatcherError):
            normalize_subpath("/ocis?x=1")

    def test_patch_assets_injects_base_and_generates_config(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            src = self.make_dist(tmp)
            dst = tmp / "dst"
            config_out = tmp / "config" / "config.json"

            summary = patch_assets(
                src_dir=src,
                dst_dir=dst,
                config_out=config_out,
                public_url="https://example.com/ocis",
                subpath="/ocis",
                theme_path="/themes/owncloud/theme.json",
                oidc_authority="https://example.com/ocis",
                oidc_metadata_url="https://example.com/ocis/.well-known/openid-configuration",
                oidc_client_id="web",
                oidc_scope="openid profile email",
                apps=["files"],
                options={"contextHelpersReadMore": True},
                extra_config={"openIdConnect": {"prompt": "login"}, "custom": {"enabled": True}},
                drawio_config=None,
                patch_absolute_urls=False,
            )

            patched_index = (dst / "index.html").read_text(encoding="utf-8")
            patched_callback = (dst / "oidc-callback.html").read_text(encoding="utf-8")
            patched_silent_redirect = (dst / "oidc-silent-redirect.html").read_text(encoding="utf-8")
            self.assertIn('<base href="/ocis/">', patched_index)
            self.assertIn('<link rel="icon" href="/ocis/img/owncloud-app-icon.png" type="image/png">', patched_index)
            self.assertFalse((dst / "index.html.gz").exists())
            self.assertIn("new URL('/ocis/web-oidc-callback'", patched_callback)
            self.assertNotIn("document.querySelector('base')", patched_callback)
            self.assertIn("new URL('/ocis/web-oidc-silent-redirect'", patched_silent_redirect)
            self.assertNotIn("document.querySelector('base')", patched_silent_redirect)

            config = json.loads(config_out.read_text(encoding="utf-8"))
            self.assertEqual(config["server"], "https://example.com/ocis")
            self.assertEqual(config["theme"], "https://example.com/ocis/themes/owncloud/theme.json")
            self.assertEqual(
                config["openIdConnect"]["metadata_url"],
                "https://example.com/ocis/.well-known/openid-configuration",
            )
            self.assertEqual(config["openIdConnect"]["prompt"], "login")
            self.assertTrue(config["custom"]["enabled"])
            self.assertEqual(summary["patched_html"], ["index.html", "oidc-callback.html", "oidc-silent-redirect.html"])
            self.assertEqual(summary["patched_signed_url_hash_references"], 1)
            self.assertEqual(summary["patched_webdav_remote_base_path_references"], 1)
            self.assertEqual(summary["patched_markdown_image_source_references"], 1)

    def test_patch_absolute_urls_only_when_enabled(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            src = self.make_dist(tmp)
            dst = tmp / "dst"

            patch_assets(
                src_dir=src,
                dst_dir=dst,
                config_out=tmp / "config.json",
                public_url="https://example.com/ocis",
                subpath="/ocis",
                theme_path="/themes/owncloud/theme.json",
                oidc_authority="https://example.com/ocis",
                oidc_metadata_url="https://example.com/ocis/.well-known/openid-configuration",
                oidc_client_id="web",
                oidc_scope="openid profile email",
                apps=["files"],
                options={"contextHelpersReadMore": True},
                extra_config={},
                drawio_config=None,
                patch_absolute_urls=True,
            )

            script = (dst / "js" / "index.mjs").read_text(encoding="utf-8")
            self.assertIn('fetch("/ocis/config.json")', script)
            self.assertIn('import("/ocis/js/chunks/demo.mjs")', script)

    def test_inject_favicon_link_replaces_existing_icon(self):
        source = '<html><head><link rel="shortcut icon" href="/favicon.ico"></head><body></body></html>'

        patched = inject_favicon_link(source, "/ocis")

        self.assertIn('<link rel="icon" href="/ocis/img/owncloud-app-icon.png" type="image/png">', patched)
        self.assertNotIn('/favicon.ico', patched)

    def test_patch_signed_url_hash_path_keeps_public_url_intact(self):
        source = (
            'async signUrl({url:e,username:n,publicToken:r,publicLinkPassword:s}){'
            'const o=new URL(e);'
            'o.searchParams.set("OC-Credential",n),o.searchParams.set("OC-Date",new Date().toISOString()),'
            'o.searchParams.set("OC-Expires",this.TTL.toString()),o.searchParams.set("OC-Verb","GET");'
            'const i=await this.createHashedKey(o.toString(),r,s);'
            'return o.searchParams.set("OC-Algo","PBKDF2/".concat(this.ITERATION_COUNT,"-SHA512")),'
            'o.searchParams.set("OC-Signature",i),o.toString()}'
        )

        patched, count = patch_signed_url_hash_path(source, "/ocis")

        self.assertEqual(count, 1)
        self.assertIn("new URL(this.baseURI).pathname", patched)
        self.assertIn("createHashedKey(__ocisSignedUrlForHash.toString(),r,s)", patched)
        self.assertIn("o.toString()", patched)

    def test_patch_signed_url_hash_path_accepts_template_literal_algorithm(self):
        source = (
            'async signUrl({url:e,username:n,publicToken:r,publicLinkPassword:s}){'
            'const o=new URL(e);'
            'o.searchParams.set("OC-Credential",n),o.searchParams.set("OC-Date",new Date().toISOString()),'
            'o.searchParams.set("OC-Expires",this.TTL.toString()),o.searchParams.set("OC-Verb","GET");'
            'const i=await this.createHashedKey(o.toString(),r,s);'
            'return o.searchParams.set("OC-Algo",`PBKDF2/${this.ITERATION_COUNT}-SHA512`),'
            'o.searchParams.set("OC-Signature",i),o.toString()}'
        )

        patched, count = patch_signed_url_hash_path(source, "/ocis")

        self.assertEqual(count, 1)
        self.assertIn("new URL(this.baseURI).pathname", patched)
        self.assertIn("createHashedKey(__ocisSignedUrlForHash.toString(),r,s)", patched)
        self.assertIn('o.searchParams.set("OC-Algo",`PBKDF2/${this.ITERATION_COUNT}-SHA512`)', patched)

    def test_patch_graph_drive_server_url_keeps_subpath(self):
        source = 'const or=t=>new URL(t.webUrl).origin,O0=({axiosClient:t,config:e})=>{}'

        patched, count = patch_graph_drive_server_url(source, "/ocis")

        self.assertEqual(count, 1)
        self.assertIn("new URL(document.baseURI).pathname", patched)
        self.assertIn('or=t=>{', patched)
        self.assertIn('__ocisDriveWebUrl.origin+(__ocisBasePath&&__ocisBasePath!=="/"?__ocisBasePath:"")', patched)

    def test_patch_webdav_remote_base_path_keeps_backend_dav_paths(self):
        source = (
            'Bx=async(t,e)=>{const n=s=>{const o=decodeURIComponent(s),i=un.normalize(un.join(e,"dav"));'
            'return s?.startsWith(i)?de(o.replace(i,""),{leadingSlash:!0,trailingSlash:!1}):o};'
            "return(await lm(t)).multistatus.response.map(({href:s,propstat:o})=>({}))};"
        )

        patched, count = patch_webdav_remote_base_path(source, "/ocis")

        self.assertEqual(count, 1)
        self.assertIn('__ocisDavPrefix="/dav"', patched)
        self.assertIn('s?.startsWith(__ocisDavPrefix)', patched)
        self.assertIn('de(o.replace(__ocisDavPrefix,""),{leadingSlash:!0,trailingSlash:!1})', patched)

    @unittest.skipUnless(shutil.which("node"), "requires Node.js to execute the patched bundle")
    def test_webdav_minifier_shape_in_ocis_9(self):
        source = (
            'function parse(s,e){const i=decodeURIComponent(s),o=Tr.normalize(Tr.join(e,"dav"));'
            'return s!=null&&s.startsWith(o)?Se(i.replace(o,""),{leadingSlash:!0,trailingSlash:!1}):i}'
        )
        patched, count = patch_webdav_remote_base_path(source, "/ocis")
        self.assertEqual(count, 1)
        harness = """
const assert = require('node:assert/strict');
const Tr = require('node:path').posix;
const Se = path => '/' + path.split('/').filter(Boolean).join('/');
for (const root of ['/ocis', '/team/files']) {
  for (const prefix of [root, '']) {
    assert.equal(parse(prefix + '/dav/spaces/drive/My%20File.txt', root), '/spaces/drive/My File.txt');
  }
}
"""
        subprocess.run(["node", "-e", patched + harness], check=True)

    def test_patch_markdown_image_sources_loads_relative_images_via_webdav_blob(self):
        source = (
            'const TK=Oe({__name:"TextEditor",props:{applicationConfig:{},currentContent:{},'
            'markdownMode:{type:Boolean,default:!1},isReadOnly:{type:Boolean,default:!1},'
            'resource:{},autoFocus:{type:Boolean,default:!0}},emits:["update:currentContent"],'
            'setup(t){return eI({markdownItConfig(s){s.renderer.rules.link_open=function(l,u,c,d,p){'
            'const f=l[u];return f.attrGet("href")&&(f.attrSet("target","_blank"),'
            'f.attrSet("rel","noopener noreferrer")),p.renderToken(l,u,c)}}}),()=>{}}});'
        )

        patched, count = patch_markdown_image_sources(source, "/ocis", "custom-web")

        self.assertEqual(count, 1)
        self.assertIn("s.renderer.rules.image=function(l,u,c,d,p)", patched)
        self.assertIn("t.resource?.webDavPath", patched)
        self.assertIn("__ocisResolveMarkdownImageSrc=__ocisSrc=>", patched)
        self.assertIn("__ocisPublicMarkdownRoute=()=>", patched)
        self.assertIn("__ocisPublicMarkdownWebDavPath=()=>", patched)
        self.assertIn('/(?:text-editor|preview)\\/public\\/([^/]+)(?:\\/(.*))?$/', patched)
        self.assertIn("webDavPath:`/public-files/${encodeURIComponent(r)}", patched)
        self.assertIn("__ocisPublicMarkdownWebDavPath()||t.resource?.webDavPath", patched)
        self.assertIn("__ocisMarkdownImageRequestHeaders=()=>", patched)
        self.assertIn("sessionStorage.getItem(`oc.publicLink.${t}.password`)", patched)
        self.assertIn('{"public-token":t.token}', patched)
        self.assertIn('Authorization=`Basic ${btoa(unescape(encodeURIComponent(`public:${n}`)))}`', patched)
        self.assertIn('__ocisMarkdownImageClientId="custom-web"', patched)
        self.assertIn('e.endsWith(`:${__ocisMarkdownImageClientId}`)', patched)
        self.assertNotIn('e.endsWith(":web")', patched)
        self.assertIn('"data-ocis-markdown-image-src"', patched)
        self.assertIn('fetch(e,{credentials:"same-origin"', patched)
        self.assertIn("headers:r", patched)
        self.assertIn("Authorization:`Bearer ${e}`", patched)
        self.assertIn("URL.createObjectURL", patched)
        self.assertIn("s.renderer.rules.link_open=function(l,u,c,d,p)", patched)
        self.assertIn('f.attrSet("rel","noopener noreferrer")', patched)

    @unittest.skipUnless(shutil.which("node"), "Node.js is required for generated JS execution")
    def test_markdown_image_resolver_does_not_shadow_minified_props(self):
        source = (
            'const TK=Oe({__name:"TextEditor",setup(PROPS){return eI({markdownItConfig(s){'
            's.renderer.rules.link_open=function(l,u,c,d,p){const f=l[u];'
            'return f.attrGet("href")&&(f.attrSet("target","_blank"),'
            'f.attrSet("rel","noopener noreferrer")),p.renderToken(l,u,c)}}})}});'
        )
        harness = r"""
const vm = require('node:vm');
const assert = require('node:assert/strict');
let input = '';
process.stdin.on('data', chunk => input += chunk);
process.stdin.on('end', () => {
  let md;
  const context = {
    URL, window: {}, document: {baseURI: 'https://example.test/ocis/'},
    location: {pathname: '/ocis/text-editor/spaces/drive/docs/file.md'},
    setTimeout: () => {},
    Oe: component => component,
    eI: config => {
      md = {renderer: {rules: {image: (tokens, idx) => tokens[idx].attrGet('src')}}};
      config.markdownItConfig(md);
    }
  };
  vm.runInNewContext(input + '\nTK.setup({resource:{webDavPath:"/spaces/drive/docs/file.md"}})', context);
  const attrs = {src: './image.svg'};
  const token = {attrGet: key => attrs[key], attrSet: (key, value) => attrs[key] = value};
  md.renderer.rules.image([token], 0, {}, {}, {});
  assert.equal(attrs['data-ocis-markdown-image-src'], '/ocis/dav/spaces/drive/docs/image.svg');
  assert.match(attrs.src, /^data:image/);
});
"""
        for props in ("t", "e", "n", "r", "i"):
            with self.subTest(props=props):
                patched, count = patch_markdown_image_sources(source.replace("PROPS", props), "/ocis")
                self.assertEqual(count, 1)
                result = subprocess.run(["node", "-e", harness], input=patched, text=True, capture_output=True)
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_requires_index_and_js(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            src = tmp / "src"
            src.mkdir()
            with self.assertRaises(PatcherError):
                patch_assets(
                    src_dir=src,
                    dst_dir=tmp / "dst",
                    config_out=tmp / "config.json",
                    public_url="https://example.com",
                    subpath="/",
                    theme_path="/themes/owncloud/theme.json",
                    oidc_authority="https://example.com",
                    oidc_metadata_url="https://example.com/.well-known/openid-configuration",
                    oidc_client_id="web",
                    oidc_scope="openid profile email",
                    apps=["files"],
                    options={"contextHelpersReadMore": True},
                    extra_config={},
                    drawio_config=None,
                    patch_absolute_urls=False,
                )

    def test_drawio_config_generates_external_app_and_assets(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            src = self.make_dist(tmp)
            dst = tmp / "dst"
            drawio_config = {
                "enabled": True,
                "editorUrl": "https://embed.diagrams.net/",
                "ui": "atlas",
                "protocol": "json",
                "formats": {
                    "drawio": {
                        "enabled": True,
                        "extension": "drawio",
                        "mimeType": "application/vnd.jgraph.mxfile",
                    },
                    "drawioSvg": {
                        "enabled": True,
                        "extension": "drawio.svg",
                        "mimeType": "image/svg+xml",
                    },
                },
                "webApp": {
                    "enabled": True,
                    "name": "drawio-editor",
                    "path": "drawio/drawio.js",
                    "displayName": "Draw.io",
                },
            }

            summary = patch_assets(
                src_dir=src,
                dst_dir=dst,
                config_out=tmp / "config.json",
                public_url="https://example.com/ocis",
                subpath="/ocis",
                theme_path="/themes/owncloud/theme.json",
                oidc_authority="https://example.com/ocis",
                oidc_metadata_url="https://example.com/ocis/.well-known/openid-configuration",
                oidc_client_id="web",
                oidc_scope="openid profile email",
                apps=["files"],
                options={"contextHelpersReadMore": True},
                extra_config={},
                drawio_config=drawio_config,
                patch_absolute_urls=False,
            )

            config = json.loads((tmp / "config.json").read_text(encoding="utf-8"))
            drawio_app = config["external_apps"][0]
            self.assertEqual(drawio_app["id"], "drawio-editor")
            self.assertEqual(drawio_app["path"], "drawio/drawio.js")
            self.assertEqual(drawio_app["config"]["editorUrl"], "https://embed.diagrams.net/")
            self.assertEqual(drawio_app["config"]["priorityExtensions"], ["drawio", "drawio.svg"])
            self.assertTrue((dst / "drawio" / "drawio.js").is_file())
            self.assertIn("drawio/drawio.js", summary["drawio_app_assets"])
            self.assertEqual(summary["patched_drawio_complex_extension_references"], 1)
            script = (dst / "js" / "index.mjs").read_text(encoding="utf-8")
            self.assertIn('"drawio.svg"', script)

    def test_drawio_extra_config_can_override_generated_external_apps(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            src = self.make_dist(tmp)
            dst = tmp / "dst"

            patch_assets(
                src_dir=src,
                dst_dir=dst,
                config_out=tmp / "config.json",
                public_url="https://example.com/ocis",
                subpath="/ocis",
                theme_path="/themes/owncloud/theme.json",
                oidc_authority="https://example.com/ocis",
                oidc_metadata_url="https://example.com/ocis/.well-known/openid-configuration",
                oidc_client_id="web",
                oidc_scope="openid profile email",
                apps=["files"],
                options={"contextHelpersReadMore": True},
                extra_config={"external_apps": [{"id": "custom", "path": "custom/app.js"}]},
                drawio_config={
                    "enabled": True,
                    "editorUrl": "https://drawio.example.com/",
                    "ui": "atlas",
                    "protocol": "json",
                    "formats": {
                        "drawio": {"enabled": True, "extension": "drawio", "mimeType": "application/vnd.jgraph.mxfile"},
                        "drawioSvg": {"enabled": False, "extension": "drawio.svg", "mimeType": "image/svg+xml"},
                    },
                    "webApp": {"enabled": True, "name": "drawio-editor", "path": "drawio/drawio.js", "displayName": "Draw.io"},
                },
                patch_absolute_urls=False,
            )

            config = json.loads((tmp / "config.json").read_text(encoding="utf-8"))
            self.assertEqual(config["external_apps"], [{"id": "custom", "path": "custom/app.js"}])

    def test_patch_drawio_complex_extension_adds_compound_extension_once(self):
        source = 'const fileExtensions={complex:["tar.bz2","tar.gz","tar.xz"]}'

        patched, count = patch_drawio_complex_extension(source)
        patched_again, count_again = patch_drawio_complex_extension(patched)

        self.assertEqual(count, 1)
        self.assertEqual(count_again, 0)
        self.assertIn('complex:["drawio.svg","tar.bz2","tar.gz","tar.xz"]', patched_again)

    def test_drawio_config_uses_custom_svg_compound_extension(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            src = self.make_dist(tmp)
            dst = tmp / "dst"

            patch_assets(
                src_dir=src,
                dst_dir=dst,
                config_out=tmp / "config.json",
                public_url="https://example.com/ocis",
                subpath="/ocis",
                theme_path="/themes/owncloud/theme.json",
                oidc_authority="https://example.com/ocis",
                oidc_metadata_url="https://example.com/ocis/.well-known/openid-configuration",
                oidc_client_id="web",
                oidc_scope="openid profile email",
                apps=["files"],
                options={"contextHelpersReadMore": True},
                extra_config={},
                drawio_config={
                    "enabled": True,
                    "editorUrl": "https://drawio.example.com/",
                    "ui": "atlas",
                    "protocol": "json",
                    "formats": {
                        "drawio": {"enabled": True, "extension": "drawio", "mimeType": "application/vnd.jgraph.mxfile"},
                        "drawioSvg": {"enabled": True, "extension": "diagram.svg", "mimeType": "image/svg+xml"},
                    },
                    "webApp": {"enabled": True, "name": "drawio-editor", "path": "drawio/drawio.js", "displayName": "Draw.io"},
                },
                patch_absolute_urls=False,
            )

            config = json.loads((tmp / "config.json").read_text(encoding="utf-8"))
            drawio_app = config["external_apps"][0]
            self.assertEqual(drawio_app["config"]["priorityExtensions"], ["drawio", "diagram.svg"])

            script = (dst / "js" / "index.mjs").read_text(encoding="utf-8")
            self.assertIn('complex:["diagram.svg","tar.bz2","tar.gz","tar.xz"]', script)

            drawio_app_js = (dst / "drawio" / "drawio.js").read_text(encoding="utf-8")
            self.assertIn("drawioSvgExtension", drawio_app_js)
            self.assertIn('e.formats&&e.formats.drawioSvg&&e.formats.drawioSvg.extension', drawio_app_js)
            self.assertIn('e.endsWith("."+n)', drawio_app_js)

    def test_runtime_config_uses_public_url_override(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            env = {
                "SRC_DIST": str(tmp / "src"),
                "DST_DIST": str(tmp / "dst"),
                "WEB_CONFIG_OUT": str(tmp / "config.json"),
                "BASE_URL": "https://example.com",
                "SUBPATH": "/ocis",
                "PUBLIC_URL": "https://cdn.example.com/custom",
            }
            original = {}
            for key, value in env.items():
                original[key] = os.environ.get(key)
                os.environ[key] = value
            try:
                runtime = build_runtime_config(type("Args", (), {"src": None, "dst": None, "config_out": None, "base_url": None, "subpath": None, "public_url": None, "oidc_authority": None, "oidc_metadata_url": None, "oidc_client_id": None, "oidc_scope": None, "theme_path": None, "apps_json": None, "options_json": None, "extra_config_json": None, "drawio_config_json": None, "patch_absolute_urls": None})())
                self.assertEqual(runtime["public_url"], "https://cdn.example.com/custom")
                self.assertEqual(runtime["oidc_authority"], "https://cdn.example.com/custom")
            finally:
                for key, value in original.items():
                    if value is None:
                        os.environ.pop(key, None)
                    else:
                        os.environ[key] = value


if __name__ == "__main__":
    unittest.main()
