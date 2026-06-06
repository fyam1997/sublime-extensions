import sublime
import sublime_plugin
import subprocess
import os


PRETTIER_EXTENSIONS = {
    ".js", ".jsx", ".mjs", ".cjs",
    ".ts", ".tsx",
    ".css", ".scss", ".less",
    ".html", ".htm",
    ".json", ".jsonc", ".json5",
    ".yaml", ".yml",
    ".md", ".mdx",
    ".graphql", ".gql",
    ".vue",
    ".svelte",
}


class PrettierFormatCommand(sublime_plugin.TextCommand):
    def run(self, edit):
        view = self.view
        file_path = view.file_name()

        print("[Reformat] triggered on:", file_path)

        if not file_path:
            sublime.status_message("Reformat: save the file first")
            return

        ext = os.path.splitext(file_path)[1].lower()
        print("[Reformat] extension:", repr(ext))

        settings = sublime.load_settings("reformat.sublime-settings")
        valid_exts = set(settings.get("extensions", list(PRETTIER_EXTENSIONS)))
        print("[Reformat] valid extensions:", sorted(valid_exts))

        if ext not in valid_exts:
            print("[Reformat] unsupported extension, skipping")
            sublime.status_message("Reformat: unsupported file type")
            return

        view.run_command("save")
        print("[Reformat] file saved")

        cmd_template = settings.get("command", "npx prettier --write \"{file}\"")
        working_dir_setting = settings.get("working_dir", "{project}")
        timeout = settings.get("timeout", 30)
        parser = settings.get("parser", "").strip()
        cmd_str = cmd_template.replace("{file}", file_path)
        if parser:
            orig = cmd_str
            cmd_str = cmd_str.replace(" --write ", " --parser " + parser + " --write ")
            print("[Reformat] parser override, cmd:", cmd_str)
        else:
            print("[Reformat] no parser set, cmd:", cmd_str)

        if working_dir_setting == "{project}":
            cwd = self._find_project_root(file_path) or os.path.dirname(file_path)
        elif working_dir_setting:
            cwd = working_dir_setting
        else:
            cwd = os.path.dirname(file_path)

        print("[Reformat] cwd:", cwd)

        try:
            env = os.environ.copy()
            if os.name == "nt":
                npm_global = os.path.join(os.environ.get("APPDATA", ""), "npm")
                print("[Reformat] npm global path:", npm_global)
                if npm_global not in env.get("PATH", ""):
                    env["PATH"] = npm_global + os.pathsep + env.get("PATH", "")
                    print("[Reformat] added npm to PATH")

            startupinfo = None
            if os.name == "nt":
                startupinfo = subprocess.STARTUPINFO()
                startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW

            print("[Reformat] running:", cmd_str)
            proc = subprocess.Popen(
                cmd_str,
                cwd=cwd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=env,
                shell=True,
                startupinfo=startupinfo,
            )

            try:
                out, err = proc.communicate(timeout=timeout)
            except subprocess.TimeoutExpired:
                proc.kill()
                out, err = proc.communicate()
                print("[Reformat] timed out")
                sublime.status_message("Prettier timed out.")
                return

            out_str = out.decode("utf-8", errors="replace").strip() if out else ""
            err_str = err.decode("utf-8", errors="replace").strip() if err else ""

            print("[Reformat] return code:", proc.returncode)
            print("[Reformat] stdout:", out_str[:500])
            print("[Reformat] stderr:", err_str[:500])

            if proc.returncode != 0:
                error_msg = err_str or out_str or "Unknown error"
                print("[Reformat] FAILED:", error_msg)

                if "No parser could be inferred" in error_msg:
                    print("[Reformat] retrying with --parser json")
                    retry_cmd = cmd_str.replace(" --write ", " --parser json --write ")
                    proc2 = subprocess.Popen(
                        retry_cmd,
                        cwd=cwd,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                        env=env,
                        shell=True,
                        startupinfo=startupinfo,
                    )
                    try:
                        out2, err2 = proc2.communicate(timeout=timeout)
                    except subprocess.TimeoutExpired:
                        proc2.kill()
                        out2, err2 = proc2.communicate()

                    out2_str = out2.decode("utf-8", errors="replace").strip() if out2 else ""
                    err2_str = err2.decode("utf-8", errors="replace").strip() if err2 else ""
                    print("[Reformat] retry return code:", proc2.returncode)
                    print("[Reformat] retry stderr:", err2_str[:500])

                    if proc2.returncode != 0:
                        msg = err2_str or out2_str or "Unknown error"
                        sublime.status_message("Reformat: " + msg[:100])
                        return
                else:
                    sublime.status_message("Reformat: " + error_msg[:100])
                    return

            view.run_command("revert")
            print("[Reformat] SUCCESS")
            sublime.status_message("Formatted with Prettier")

        except Exception as e:
            print("[Reformat] EXCEPTION:", str(e))
            sublime.status_message("Reformat error: " + str(e)[:100])

    def _find_project_root(self, file_path):
        markers = [".git", "package.json", ".prettierrc", ".prettierrc.json",
                   ".prettierrc.yaml", ".prettierrc.yml", ".prettierrc.toml",
                   ".prettierrc.js", "prettier.config.js"]
        dir_path = os.path.dirname(file_path)
        while True:
            for marker in markers:
                if os.path.exists(os.path.join(dir_path, marker)):
                    return dir_path
            parent = os.path.dirname(dir_path)
            if parent == dir_path:
                return None
            dir_path = parent

    def is_enabled(self):
        return self.view.file_name() is not None

    def is_visible(self):
        file_path = self.view.file_name()
        if not file_path:
            return False
        ext = os.path.splitext(file_path)[1].lower()
        settings = sublime.load_settings("reformat.sublime-settings")
        valid_exts = set(settings.get("extensions", list(PRETTIER_EXTENSIONS)))
        return ext in valid_exts
