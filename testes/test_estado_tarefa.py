#!/usr/bin/env python3
"""Regressões isoladas: estado, migração, escopo, diff e terminais de tentativa."""
import concurrent.futures
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout

ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT / "scripts/estado_tarefa.py"
spec = importlib.util.spec_from_file_location("estado_tarefa", CORE)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

class StateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        self.task = self.root / "work/tarefas/uma"
        self.task.mkdir(parents=True)
        self.cwd = Path.cwd()
        os.chdir(self.repo)
        self.addCleanup(os.chdir, self.cwd)
        self.addCleanup(self.temp.cleanup)

    def quiet(self, fun, *args, **kwargs):
        with redirect_stdout(io.StringIO()):
            return fun(*args, **kwargs)

    def proved_mark(self, task, number, status, names, **kwargs):
        # Etapas mecânicas de fixture registram prova explícita e um artefato real.
        if status.split(":", 1)[0] == "feita":
            if not names:
                (task / "proof.txt").write_text("fixture: conferência mecânica")
                names = ["proof.txt"]
            kwargs.setdefault("evidence", "fixture: conferência mecânica registrada")
        return self.quiet(m.mark, task, number, status, names, **kwargs)

    def cli(self, *args):
        return subprocess.run(["python3", str(CORE), *map(str, args)], capture_output=True, text=True)

    def init(self):
        self.quiet(m.init, self.task, self.repo)

    def base(self, *names):
        self.quiet(m.base, self.task, names, exclusive=True)

    def state(self):
        return json.loads((self.task / "estado.json").read_text())

    def diff(self, *names):
        self.quiet(m.diff, self.task, names)
        return (self.task / "diff.patch").read_bytes()

    def test_quarto_agente_so_com_conta_grave_aberta(self):
        self.init()
        (self.task / "pacote.md").write_text("pacote")
        def abre(n, agente="revisor", **k):
            self.quiet(m.attempt_start, self.task, "t%d" % n, agente, "pacote.md", "r%d.md" % n, category="forte", max_parallel=9, **k)
        for n in range(1, 4):
            abre(n, "revisor %d" % n)
        with self.assertRaisesRegex(m.Invalid, "teto de 3 agentes"):
            abre(4, "revisor 4")
        with self.assertRaisesRegex(m.Invalid, "teto de 3 agentes"):
            abre(4, "revisor 4", grave="A-1")
        abre(5, "Resina varredura")
        self.quiet(m.attempt_interrupt, self.task, "t3", "caiu", 10)
        abre(6, "revisor 3", resume="t3")
        for sev, conta in (("MÉDIO", "P-1"), ("ALTO", "P-2")):
            subprocess.run(["python3", str(CORE.parent / "razao.py"), "abrir", str(self.task), "--gravidade", sev, "--onde", "a.py:1", "--texto", "x"], check=True, capture_output=True)
        with self.assertRaisesRegex(m.Invalid, "P-2"):
            abre(7, "conferente", grave="P-1")
        abre(7, "conferente", grave="P-2")
        estado = self.state()
        self.assertEqual("P-2", estado["attempts"]["t7"]["achado_grave"])
        abre(8, "conserto do orquestrador")
        with self.assertRaisesRegex(m.Invalid, "leve à pessoa"):
            abre(9, "outro conferente", grave="P-2")

    def test_tarefa_de_antes_do_teto_segue_sem_ele(self):
        self.init()
        estado = self.state()
        del estado["teto_agentes"]
        self.quiet(m.save, self.task, estado)
        (self.task / "pacote.md").write_text("pacote")
        for n in range(1, 6):
            self.quiet(m.attempt_start, self.task, "t%d" % n, "a%d" % n, "pacote.md", "r%d.md" % n, category="forte", max_parallel=9)

    def test_init_snapshots_staged_unstaged_without_index_change(self):
        p = self.repo / "tracked"
        p.write_text("staged\n")
        subprocess.run(["git", "add", "tracked"], check=True)
        index = (self.repo / ".git/index").read_bytes()
        p.write_text("preexisting unstaged\n")
        self.init()
        self.base("tracked")
        self.assertEqual(index, (self.repo / ".git/index").read_bytes())
        p.write_text("task version\n")
        patch = self.diff("tracked")
        self.assertIn(b"-preexisting unstaged", patch)
        self.assertNotIn(b"-staged", patch)
        self.assertEqual(index, (self.repo / ".git/index").read_bytes())

    def test_diff_requires_explicit_exclusivity(self):
        (self.repo / "a").write_text("x")
        self.init()
        with self.assertRaisesRegex(m.Invalid, "não prova autoria"):
            m.base(self.task, ["a"])
        with self.assertRaisesRegex(m.Invalid, "escopo exclusivo"):
            m.diff(self.task, ["a"])

    def test_diff_refuses_legacy_without_inventing_head_base(self):
        (self.task / "registro.md").write_text("legacy")
        self.proved_mark(self.task, "0", "pendente", [])
        with self.assertRaisesRegex(m.Invalid, "sem base verificável"):
            m.diff(self.task, ["a"])

    def test_acquisition_after_edit_is_refused(self):
        (self.repo / "a").write_text("before")
        self.init()
        (self.repo / "a").write_text("edited")
        with self.assertRaisesRegex(m.Invalid, "antes da aquisição"):
            self.base("a")

    def test_scope_conflict_release_and_isolation(self):
        (self.repo / "a").write_text("before")
        self.init()
        other = self.root / "work/tarefas/outra"
        other.mkdir()
        self.quiet(m.init, other, self.repo)
        self.base("a")
        with self.assertRaisesRegex(m.Invalid, "outra tarefa"):
            m.base(other, ["a"], exclusive=True)
        self.quiet(m.release, self.task)
        self.quiet(m.base, other, ["a"], exclusive=True)

    def test_diff_failure_preserves_last_patch(self):
        (self.repo / "a").write_text("before")
        self.init()
        self.base("a")
        (self.task / "diff.patch").write_text("old patch")
        with self.assertRaises(m.Invalid):
            self.diff("outside")
        self.assertEqual("old patch", (self.task / "diff.patch").read_text())

    def test_file_outside_repo_rejected(self):
        self.init()
        with self.assertRaisesRegex(m.Invalid, "fora do repositório"):
            self.base(str(self.root / "outside"))

    def test_symlink_parent_cannot_escape_repo(self):
        (self.repo / "escape").symlink_to(self.root, target_is_directory=True)
        self.init()
        with self.assertRaisesRegex(m.Invalid, "fora do repositório"):
            self.base("escape/outside")

    def assert_patch(self, old, new, name="a"):
        p = self.repo / name
        p.parent.mkdir(parents=True, exist_ok=True)
        if old is not None:
            p.write_bytes(old)
        self.init()
        self.base(name)
        if new is None:
            p.unlink()
        else:
            p.write_bytes(new)
        patch = self.diff(name)
        if old is None:
            p.unlink()
        else:
            p.write_bytes(old)
        proc = subprocess.run(["git", "apply", "--check", "--binary", "-"], input=patch, capture_output=True)
        self.assertEqual(0, proc.returncode, proc.stderr.decode())
        subprocess.run(["git", "apply", "--binary", "-"], input=patch, check=True)
        self.assertEqual(new, p.read_bytes() if p.exists() else None)
        return patch

    def test_added_file_patch_applies(self):
        self.assert_patch(None, b"new\n")

    def test_removed_file_patch_applies(self):
        self.assert_patch(b"old\n", None)

    def test_modified_file_patch_applies(self):
        self.assert_patch(b"old\n", b"new\n")

    def test_binary_patch_applies(self):
        self.assert_patch(b"\0old", b"\0new")

    def test_path_with_spaces_patch_applies(self):
        self.assert_patch(b"old\n", b"new\n", "dir/file with spaces")

    def test_executable_mode_in_diff(self):
        p = self.repo / "run.sh"
        p.write_text("x\n")
        p.chmod(0o644)
        self.init()
        self.base("run.sh")
        p.chmod(0o755)
        patch = self.diff("run.sh")
        self.assertIn(b"old mode 100644", patch)
        self.assertIn(b"new mode 100755", patch)

    def test_symlink_target_in_diff(self):
        p = self.repo / "link"
        p.symlink_to("old")
        self.init()
        self.base("link")
        p.unlink()
        p.symlink_to("new")
        patch = self.diff("link")
        self.assertIn(b"120000", patch)
        self.assertIn(b"-old", patch)
        self.assertIn(b"+new", patch)

    def test_unchanged_and_duplicate_scope(self):
        (self.repo / "a").write_text("before")
        self.init()
        self.base("a", "a")
        self.assertEqual(b"", self.diff("a", "a"))

    def test_new_unknown_path_cannot_be_claimed_after_creation(self):
        self.init()
        (self.repo / "new").write_text("made too soon")
        with self.assertRaisesRegex(m.Invalid, "antes da aquisição"):
            self.base("new")

    def test_corrupt_json_never_falls_back_to_markdown(self):
        self.init()
        (self.task / "estado.json").write_text("{")
        with self.assertRaisesRegex(m.Invalid, "estado.json inválido"):
            m.check(self.task)

    def test_empty_markdown_never_means_done(self):
        (self.task / "progresso.md").write_text("")
        with self.assertRaisesRegex(m.Invalid, "incompleto"):
            m.check(self.task)

    def test_legacy_migration_preserves_recorded_hashes(self):
        (self.task / "a").write_text("first")
        fp = m.digest(b"first")[:12]
        state = m.empty(self.task)
        state["stages"]["0"].update(status="feita", artifacts={"a": {"sha256": fp}})
        (self.task / "progresso.md").write_text(m.markdown(state))
        (self.task / "a").write_text("changed")
        legacy = (self.task / "progresso.md").read_bytes()
        self.assertEqual(1, self.quiet(m.check, self.task))
        # Conferir só lê tarefa legada: nada gravado, arquivo original intacto.
        self.assertFalse((self.task / "estado.json").exists())
        self.assertEqual(legacy, (self.task / "progresso.md").read_bytes())
        self.proved_mark(self.task, "1", "feita", [])
        self.assertEqual(fp, self.state()["stages"]["0"]["artifacts"]["a"]["sha256"])
        self.assertEqual(legacy, (self.task / "progresso.legado.md").read_bytes())

    def legacy_project(self):
        proj = self.root / "proj"
        subprocess.run(["git", "init", "-q", str(proj)], check=True)
        (proj / ".gitignore").write_text(".claude/\n")
        work = proj / ".claude/seiva"
        task = work / "tarefas/antiga"
        task.mkdir(parents=True)
        (work / "perfil.md").write_text("perfil\n")
        (task / "registro.md").write_text("registro\n")
        state = m.empty(task)
        for n in range(6):
            name = "../../perfil.md" if n == 0 else "registro.md"
            data = (work / "perfil.md") if n == 0 else (task / "registro.md")
            state["stages"][str(n)].update(status="feita", artifacts={name: {"sha256": m.digest(data.read_bytes())[:12]}})
        state["stages"]["6"]["status"] = "em-curso: adendo parcial"
        (task / "progresso.md").write_text(m.markdown(state))
        return work, task

    def test_legacy_shared_profile_resumes_at_real_stage(self):
        work, task = self.legacy_project()
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(1, m.check(task))
        self.assertIn("../../perfil.md confere", out.getvalue())
        self.assertIn("LEGADO SEM PROVA", out.getvalue())
        self.assertIn("PROXIMA 6 Construir", out.getvalue())
        self.assertFalse((task / "estado.json").exists())
        out = io.StringIO()
        with redirect_stdout(out):
            m.pending(work)
        self.assertIn("6 Construir · em-curso: adendo parcial", out.getvalue())
        self.assertIn("legado sem prova: 0,1,2,3,4,5", out.getvalue())

    def test_pending_survives_one_invalid_task(self):
        work, task = self.legacy_project()
        bad = work / "tarefas/quebrada"
        bad.mkdir()
        (bad / "estado.json").write_text("{")
        out = io.StringIO()
        with redirect_stdout(out):
            m.pending(work)
        self.assertIn("INVALIDA", out.getvalue())
        self.assertIn("6 Construir", out.getvalue())

    def test_skipped_stage_requires_reason(self):
        with self.assertRaisesRegex(m.Invalid, "exige motivo"):
            self.quiet(m.mark, self.task, "9", "pulada", [])
        with self.assertRaisesRegex(m.Invalid, "exige motivo"):
            self.quiet(m.mark, self.task, "7", "pulada:  ", [])
        self.quiet(m.mark, self.task, "9", "pulada: cancelada pelo usuário", [])
        self.assertEqual("pulada: cancelada pelo usuário", self.state()["stages"]["9"]["status"])

    def test_submodule_recorded_as_gitlink(self):
        lib = self.root / "lib"
        subprocess.run(["git", "init", "-q", str(lib)], check=True)
        (lib / "x").write_text("x")
        g = ["-c", "user.email=t@t", "-c", "user.name=t"]
        subprocess.run(["git", "-C", str(lib), *g, "add", "x"], check=True)
        subprocess.run(["git", "-C", str(lib), *g, "commit", "-qm", "x"], check=True)
        subprocess.run(["git", "-C", str(self.repo), "-c", "protocol.file.allow=always", *g,
                        "submodule", "add", "-q", str(lib), "lib"], check=True, capture_output=True)
        self.init()
        files = self.state()["baseline"]["files"]
        self.assertEqual("160000", files["lib"]["mode"])
        with self.assertRaisesRegex(m.Invalid, "arquivo regular"):
            self.base("lib")

    def test_duplicate_legacy_stage_rejected(self):
        state = m.empty(self.task)
        md = m.markdown(state)
        (self.task / "progresso.md").write_text(md + "| 0 Terreno | feita | | |\n")
        with self.assertRaisesRegex(m.Invalid, "legado inválido"):
            m.check(self.task)

    def test_json_authority_repairs_markdown(self):
        self.init()
        self.proved_mark(self.task, "1", "em-curso", [])
        (self.task / "progresso.md").write_text("corrupted projection")
        self.quiet(m.check, self.task)
        self.assertIn("| 1 Triagem | em-curso", (self.task / "progresso.md").read_text())

    def test_mark_missing_artifact_does_not_create_state(self):
        with self.assertRaises(m.Invalid):
            m.mark(self.task, "0", "feita", ["missing"])
        self.assertFalse((self.task / "estado.json").exists())
        self.assertFalse((self.task / "progresso.md").exists())

    def test_hash_change_warns_without_redoing_completed_stage(self):
        (self.task / "a").write_text("first")
        self.proved_mark(self.task, "0", "feita", ["a"])
        (self.task / "a").write_text("other")
        out = io.StringIO()
        with redirect_stdout(out):
            rc = m.check(self.task)
        self.assertEqual(1, rc)
        self.assertIn("PROXIMA 0 Terreno", out.getvalue())
        self.assertIn("NAO-COMPROVADA", out.getvalue())
        self.assertEqual("feita", self.state()["stages"]["0"]["status"])

    def test_only_explicit_hash_dependencies_invalidate_stage(self):
        (self.task / "source").write_text("first")
        self.proved_mark(self.task, "0", "feita", [])
        self.proved_mark(self.task, "1", "feita", [], deps=["source"])
        self.proved_mark(self.task, "2", "feita", [])
        (self.task / "source").write_text("other")
        out = io.StringIO()
        with redirect_stdout(out):
            m.check(self.task)
        self.assertIn("PROXIMA 1 Triagem", out.getvalue())
        self.assertEqual("feita", self.state()["stages"]["2"]["status"])

    def test_concurrent_marks_keep_both_updates(self):
        self.init()
        (self.task / "proof.txt").write_text("checked")
        def run(n):
            return subprocess.run(["python3", str(CORE), "mark", str(self.task), str(n), "feita", "proof.txt",
                                   "--evidence", "fixture: checked"],
                                  capture_output=True)
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(run, [1, 2]))
        self.assertTrue(all(p.returncode == 0 for p in results))
        self.assertEqual(["feita", "feita"], [self.state()["stages"][str(n)]["status"] for n in [1, 2]])

    def test_pending_searches_beyond_twenty_completed_tasks(self):
        self.init()
        for n in range(25):
            task = self.root / ("work/tarefas/done-%02d" % n)
            task.mkdir()
            self.proved_mark(task, "9", "feita", [])
        out = io.StringIO()
        with redirect_stdout(out):
            m.pending(self.root / "work")
        self.assertIn(str(self.task), out.getvalue())

    def test_pending_uses_state_update_time_not_directory_time(self):
        self.init()
        other = self.root / "work/tarefas/other"
        other.mkdir()
        self.proved_mark(other, "0", "pendente", [])
        # directory mtime intentionally newer, state file intentionally older
        os.utime(self.task, (100, 100))
        os.utime(other, (200, 200))
        os.utime(self.task / "estado.json", (500, 500))
        os.utime(self.task / "progresso.md", (500, 500))
        os.utime(other / "estado.json", (300, 300))
        os.utime(other / "progresso.md", (300, 300))
        out = io.StringIO()
        with redirect_stdout(out):
            m.pending(self.root / "work")
        self.assertTrue(out.getvalue().startswith(str(self.task)))

    def start(self, report_preexisting=False):
        (self.task / "package.md").write_text("instructions")
        if report_preexisting:
            (self.task / "report.md").write_text("old report")
        self.quiet(m.attempt_start, self.task, "r1", "agent", "package.md", "report.md", category="padrao")

    def report(self, text):
        # O produtor da fixture escreve o envelope ao terminar, antes da confirmação.
        task_id = self.state()["task_id"]
        (self.task / "report.md").write_text(text + "\n<!-- seiva:fim " + task_id + " r1 -->\n")

    def complete(self):
        self.quiet(m.attempt_complete, self.task, "r1", "concluido", ["report.md"], "test passed")

    def test_existing_report_is_not_terminal(self):
        self.start(report_preexisting=True)
        self.assertFalse(m.attempt_valid(self.task, self.state(), "r1"))
        with self.assertRaisesRegex(m.Invalid, "preexistente|marcador final"):
            self.complete()

    def test_terminal_binds_task_attempt_artifacts_evidence(self):
        self.start()
        self.report("current report")
        self.complete()
        state = self.state()
        terminal = state["attempts"]["r1"]["terminal"]
        self.assertEqual(state["task_id"], terminal["task_id"])
        self.assertEqual("r1", terminal["attempt_id"])
        self.assertEqual("test passed", terminal["evidence"])
        self.assertTrue(m.attempt_valid(self.task, state, "r1"))
        (self.task / "report.md").write_text("later edit")
        self.assertFalse(m.attempt_valid(self.task, state, "r1"))

    def test_terminal_without_evidence_refused(self):
        self.start()
        self.report("current")
        with self.assertRaisesRegex(m.Invalid, "evidência"):
            m.attempt_complete(self.task, "r1", "concluido", ["report.md"], "")
        self.assertIsNone(self.state()["attempts"]["r1"]["terminal"])

    def test_terminal_missing_report_or_changed_package_refused(self):
        self.start()
        with self.assertRaisesRegex(m.Invalid, "relatório explícito"):
            m.attempt_complete(self.task, "r1", "concluido", [], "proof")
        self.report("current")
        (self.task / "package.md").write_text("new instructions")
        with self.assertRaisesRegex(m.Invalid, "pacote mudou"):
            self.complete()

    def test_attempt_id_cannot_be_reused(self):
        self.start()
        with self.assertRaisesRegex(m.Invalid, "já registrada"):
            self.start()

    def test_partial_is_terminal_but_not_complete(self):
        self.start()
        self.quiet(m.attempt_complete, self.task, "r1", "parcial", [], "blocked by missing capability")
        self.assertFalse(m.attempt_valid(self.task, self.state(), "r1"))
        with self.assertRaisesRegex(m.Invalid, "já terminal"):
            self.complete()

    def test_cli_options_before_paths(self):
        (self.repo / "a").write_text("first")
        self.init()
        proc = self.cli("base", self.task, "--exclusive", "a")
        self.assertEqual(0, proc.returncode, proc.stderr)

    def test_cli_bad_stage_is_error_and_no_files_created(self):
        proc = self.cli("mark", self.task, "10", "feita")
        self.assertEqual(2, proc.returncode)
        self.assertFalse((self.task / "estado.json").exists())

    def test_check_does_not_change_progress_timestamp(self):
        self.init()
        stamp = (self.task / "estado.json").stat().st_mtime_ns
        self.quiet(m.check, self.task)
        self.assertEqual(stamp, (self.task / "estado.json").stat().st_mtime_ns)

    def test_check_repairs_missing_markdown_from_json(self):
        self.init()
        (self.task / "progresso.md").unlink()
        self.quiet(m.check, self.task)
        self.assertEqual(10, sum(line.startswith("| ") and len(line) > 2 and line[2].isdigit()
                                 for line in (self.task / "progresso.md").read_text().splitlines()))

    def test_corrupt_baseline_refuses_to_replace_previous_diff(self):
        (self.repo / "a").write_text("before")
        self.init()
        self.base("a")
        state = self.state()
        state["baseline"]["files"]["a"]["data"] = "YmFk"
        (self.task / "estado.json").write_text(json.dumps(state))
        (self.task / "diff.patch").write_text("previous")
        with self.assertRaisesRegex(m.Invalid, "base corrompida"):
            self.diff("a")
        self.assertEqual("previous", (self.task / "diff.patch").read_text())

    # --- Foto da base enxuta: arquivo igual ao HEAD guarda só o id do blob ---
    def commit(self, *names):
        g = ["-c", "user.name=t", "-c", "user.email=t@t"]
        subprocess.run(["git", *g, "add", "--", *names], check=True)
        subprocess.run(["git", *g, "commit", "-qm", "base"], check=True)

    def test_baseline_keeps_content_only_for_files_different_from_head(self):
        (self.repo / "igual").write_text("igual ao HEAD\n")
        (self.repo / "mexido").write_text("versão do HEAD\n")
        (self.repo / "modo").write_text("x\n")
        (self.repo / "modo").chmod(0o644)
        os.symlink("igual", self.repo / "link")
        self.commit("igual", "mexido", "modo", "link")
        (self.repo / "mexido").write_text("alterado antes da tarefa\n")
        (self.repo / "modo").chmod(0o755)
        (self.repo / "novo").write_text("não rastreado\n")
        self.init()
        files = self.state()["baseline"]["files"]
        for rel in ("igual", "link"):
            self.assertNotIn("data", files[rel], rel)
            self.assertTrue(files[rel]["git_blob"], rel)
        for rel in ("mexido", "modo", "novo"):
            self.assertIn("data", files[rel], rel)
            self.assertNotIn("git_blob", files[rel], rel)

    def test_diff_of_file_equal_to_head_reads_base_from_git(self):
        p = self.repo / "a"
        p.write_bytes(b"old\n")
        self.commit("a")
        self.init()
        self.base("a")
        self.assertNotIn("data", self.state()["baseline"]["files"]["a"])
        p.write_bytes(b"new\n")
        patch = self.diff("a")
        self.assertIn(b"-old", patch)
        self.assertIn(b"+new", patch)
        # A base continua valendo depois de outro commit mexer no HEAD.
        self.commit("a")
        self.assertEqual(patch, self.diff("a"))
        p.write_bytes(b"old\n")
        subprocess.run(["git", "apply", "--binary", "-"], input=patch, check=True)
        self.assertEqual(b"new\n", p.read_bytes())

    def test_old_state_with_inline_content_still_diffs(self):
        p = self.repo / "a"
        p.write_bytes(b"old\n")
        self.commit("a")
        self.init()
        self.base("a")
        state = self.state()
        entry = state["baseline"]["files"]["a"]
        del entry["git_blob"]
        entry["data"] = "b2xkCg=="
        (self.task / "estado.json").write_text(json.dumps(state))
        p.write_bytes(b"new\n")
        self.assertIn(b"-old", self.diff("a"))

    def test_missing_git_object_refuses_diff(self):
        p = self.repo / "a"
        p.write_bytes(b"old\n")
        self.commit("a")
        self.init()
        self.base("a")
        state = self.state()
        state["baseline"]["files"]["a"]["git_blob"] = "0" * 40
        (self.task / "estado.json").write_text(json.dumps(state))
        (self.task / "diff.patch").write_text("previous")
        p.write_bytes(b"new\n")
        with self.assertRaisesRegex(m.Invalid, "o git não entregou o objeto"):
            self.diff("a")
        self.assertEqual("previous", (self.task / "diff.patch").read_text())

    def test_shallow_clone_error_names_commit_and_fetch_recovers(self):
        p = self.repo / "a"
        p.write_bytes(b"old\n")
        self.commit("a")
        self.init()
        head = self.state()["baseline"]["head"]
        p.write_bytes(b"depois\n")
        self.commit("a")
        clone = self.root / "clone"
        subprocess.run(["git", "clone", "-q", "--depth=1", self.repo.as_uri(), str(clone)], check=True)
        state = self.state()
        state["repository"] = str(clone.resolve())
        (self.task / "estado.json").write_text(json.dumps(state))
        os.chdir(clone)
        (clone / "a").write_bytes(b"old\n")
        self.base("a")
        (clone / "a").write_bytes(b"new\n")
        with self.assertRaisesRegex(m.Invalid, "busque o commit da base, " + head):
            self.diff("a")
        subprocess.run(["git", "fetch", "-q", "--unshallow"], check=True)
        self.assertIn(b"-old", self.diff("a"))

    def test_filtered_file_keeps_disk_bytes_in_baseline(self):
        # Com autocrlf o blob do HEAD tem LF e o disco tem CRLF: a base precisa ser o disco.
        subprocess.run(["git", "config", "core.autocrlf", "true"], check=True)
        p = self.repo / "a"
        p.write_bytes(b"old\r\n")
        self.commit("a")
        self.assertEqual(b"old\n", subprocess.run(["git", "cat-file", "blob", "HEAD:a"], check=True,
                                                  capture_output=True).stdout)
        self.init()
        self.base("a")
        self.assertIn("data", self.state()["baseline"]["files"]["a"])
        p.write_bytes(b"new\r\n")
        self.assertIn(b"-old\r\n", self.diff("a"))

    def test_wrong_blob_content_is_corruption(self):
        (self.repo / "a").write_bytes(b"old\n")
        (self.repo / "b").write_bytes(b"outro\n")
        self.commit("a", "b")
        self.init()
        self.base("a")
        state = self.state()
        state["baseline"]["files"]["a"]["git_blob"] = state["baseline"]["files"]["b"]["git_blob"]
        (self.task / "estado.json").write_text(json.dumps(state))
        (self.repo / "a").write_bytes(b"new\n")
        with self.assertRaisesRegex(m.Invalid, "base corrompida"):
            self.diff("a")

    def test_baseline_size_does_not_grow_with_committed_content(self):
        for i in range(50):
            (self.repo / ("f%02d" % i)).write_bytes(os.urandom(4000))
        self.commit(*["f%02d" % i for i in range(50)])
        self.init()
        # 200 KB rastreados e iguais ao HEAD: o estado guarda ids, não conteúdo.
        self.assertLess((self.task / "estado.json").stat().st_size, 40000)

    def test_schema_rejects_empty_artifact_hash(self):
        self.init()
        state = self.state()
        state["stages"]["0"].update(status="feita", artifacts={"a": {"sha256": ""}})
        (self.task / "estado.json").write_text(json.dumps(state))
        with self.assertRaisesRegex(m.Invalid, "estado.json inválido"):
            self.quiet(m.check, self.task)

    def test_cli_write_failure_does_not_report_success(self):
        from unittest.mock import patch
        self.init()
        (self.task / "proof.txt").write_text("checked")
        with patch.object(m.os, "replace", side_effect=PermissionError("denied")):
            with redirect_stdout(io.StringIO()):
                self.assertEqual(2, m.main(["mark", str(self.task), "0", "feita", "proof.txt",
                                           "--evidence", "fixture: checked"]))
        self.assertEqual("pendente", self.state()["stages"]["0"]["status"])

    def test_stage_done_requires_artifacts_and_explicit_proof(self):
        (self.task / "report.md").write_text("STATUS: parcial")
        with self.assertRaisesRegex(m.Invalid, "exige artefatos"):
            m.mark(self.task, "0", "feita", [])
        with self.assertRaisesRegex(m.Invalid, "exige artefatos"):
            m.mark(self.task, "0", "feita", ["report.md"])
        self.assertFalse((self.task / "estado.json").exists())

    def test_stage_can_link_only_valid_completed_attempt(self):
        self.start()
        self.report("partial report")
        with self.assertRaisesRegex(m.Invalid, "conclusão válida"):
            m.mark(self.task, "0", "feita", ["report.md"], attempt="r1")
        self.complete()
        self.quiet(m.mark, self.task, "0", "feita", ["report.md"], attempt="r1")
        self.assertTrue(m.stage_valid(self.task, self.state(), self.state()["stages"]["0"]))
        (self.task / "report.md").write_text("later edit")
        self.assertFalse(m.stage_valid(self.task, self.state(), self.state()["stages"]["0"]))

    def test_stage_link_rejects_unbound_artifact(self):
        self.start()
        self.report("current report")
        self.complete()
        (self.task / "other.md").write_text("not produced by attempt")
        with self.assertRaisesRegex(m.Invalid, "não conferem"):
            m.mark(self.task, "0", "feita", ["other.md"], attempt="r1")

    def test_legacy_done_without_proof_requires_revalidation(self):
        state = m.empty(self.task)
        for stage in state["stages"].values():
            stage["status"] = "feita"
        (self.task / "progresso.md").write_text(m.markdown(state))
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(1, m.check(self.task))
        self.assertIn("PROXIMA 0 Terreno", out.getvalue())
        self.assertNotIn("PROXIMA nenhuma", out.getvalue())

    def test_terminal_rejects_empty_truncated_and_other_attempt_report(self):
        self.start()
        for text in ["", "STATUS: concluido", "<!-- seiva:fim " + self.state()["task_id"] + " r1 -->",
                     "content\n<!-- seiva:fim " + self.state()["task_id"] + " r0 -->",
                     "content\n<!-- seiva:fim other-task r1 -->"]:
            (self.task / "report.md").write_text(text)
            with self.assertRaisesRegex(m.Invalid, "vazio, truncado"):
                self.complete()
            self.assertIsNone(self.state()["attempts"]["r1"]["terminal"])

    def test_terminal_rejects_declared_partial_even_with_footer(self):
        self.start()
        self.report("STATUS: parcial")
        with self.assertRaisesRegex(m.Invalid, "status parcial"):
            self.complete()

    def test_task_lock_refuses_symlink_and_hardlink(self):
        target = self.root / "outside-lock"
        target.write_text("preserve")
        (self.task / ".estado.lock").symlink_to(target)
        proc = self.cli("init", self.task)
        self.assertEqual(2, proc.returncode)
        self.assertEqual("preserve", target.read_text())
        (self.task / ".estado.lock").unlink()
        os.link(target, self.task / ".estado.lock")
        proc = self.cli("init", self.task)
        self.assertEqual(2, proc.returncode)
        self.assertEqual("preserve", target.read_text())

    def test_artifact_requires_task_or_declared_repository_scope(self):
        outside = self.root / "outside"
        outside.write_text("private")
        with self.assertRaisesRegex(m.Invalid, "fora do escopo"):
            m.mark(self.task, "0", "feita", [str(outside)], evidence="checked")
        self.quiet(m.mark, self.task, "0", "feita", [str(outside)], evidence="checked",
                   allow_roots=[self.root])
        self.assertTrue(m.stage_valid(self.task, self.state(), self.state()["stages"]["0"]))

    def test_artifact_rejects_parent_symlink(self):
        target = self.task / "actual"
        target.mkdir()
        (target / "proof.txt").write_text("checked")
        (self.task / "alias").symlink_to(target, target_is_directory=True)
        with self.assertRaisesRegex(m.Invalid, "pai simbólico"):
            m.mark(self.task, "0", "feita", ["alias/proof.txt"], evidence="checked")

    def test_missing_diff_path_is_failure_not_success(self):
        self.init()
        self.base("missing")
        with self.assertRaisesRegex(m.Invalid, "ausente na base"):
            self.diff("missing")
        self.assertFalse((self.task / "diff.patch").exists())

    def test_running_attempt_blocks_new_id_for_same_job_or_report(self):
        self.start()
        with self.assertRaisesRegex(m.Invalid, "running sobreposta"):
            m.attempt_start(self.task, "r2", "agent", "package.md", "different.md", category="padrao")
        (self.task / "other-package.md").write_text("different instructions")
        with self.assertRaisesRegex(m.Invalid, "running sobreposta"):
            m.attempt_start(self.task, "r2", "other-agent", "other-package.md", "report.md", category="padrao")
        # Caminho absoluto e relativo do mesmo relatório não autorizam duplicação.
        with self.assertRaisesRegex(m.Invalid, "running sobreposta"):
            m.attempt_start(self.task, "r2", "other-agent", "other-package.md", str(self.task / "report.md"), category="padrao")

    def test_cancelled_attempt_allows_explicit_retry_with_new_id(self):
        self.start()
        self.quiet(m.attempt_complete, self.task, "r1", "cancelled", [], "runtime confirmou cancelamento")
        self.quiet(m.attempt_start, self.task, "r2", "agent", "package.md", "report.md", category="padrao")
        self.assertEqual("running", self.state()["attempts"]["r2"]["status"])

    def test_check_lists_running_attempt_without_inventing_runtime_liveness(self):
        self.start()
        out = io.StringIO()
        with redirect_stdout(out):
            m.check(self.task)
        self.assertIn("TENTATIVA r1 running", out.getvalue())
        self.assertIn("registro não prova processo vivo", out.getvalue())
        self.assertIn("consulte a ferramenta de execução", out.getvalue())

    # --- Ajustes 1.7.0: interrupção, modelo, contexto, medição, migração retroativa ---

    def stale(self, aid="r1", minutes=60):
        import datetime as dt
        st = self.state()
        old = (dt.datetime.now().astimezone() - dt.timedelta(minutes=minutes)).isoformat(timespec="seconds")
        st["attempts"][aid]["last_seen_at"] = old
        st["attempts"][aid]["started_at"] = old
        (self.task / "estado.json").write_text(json.dumps(st))

    def test_sweep_turns_stale_running_into_interrupted_without_redispatch(self):
        self.start()
        self.quiet(m.attempt_sweep, self.task)
        self.assertEqual("running", self.state()["attempts"]["r1"]["status"])  # sinal recente: nada muda
        self.stale()
        out = io.StringIO()
        with redirect_stdout(out):
            m.attempt_sweep(self.task)
        self.assertIn("INTERROMPIDAS r1", out.getvalue())
        a = self.state()["attempts"]["r1"]
        self.assertEqual("interrompida", a["status"])
        self.assertIsNone(a["terminal"])
        self.assertIsNone(a["interruption"]["tokens_spent"])

    def test_check_sweeps_automatically_and_fails_until_decision(self):
        self.start()
        self.stale()
        out = io.StringIO()
        with redirect_stdout(out):
            code = m.check(self.task)
        self.assertIn("VARREDURA automática", out.getvalue())
        self.assertEqual("interrompida", self.state()["attempts"]["r1"]["status"])
        self.assertEqual(1, code)

    def test_report_write_counts_as_signal(self):
        self.start()
        self.stale()
        (self.task / "report.md").write_text("trabalho em andamento")  # relatório gravado agora = sinal de vida
        self.quiet(m.attempt_sweep, self.task)
        self.assertEqual("running", self.state()["attempts"]["r1"]["status"])

    def test_watch_marks_stale_and_stops_when_nothing_runs(self):
        self.start()
        self.stale()
        out = io.StringIO()
        with redirect_stdout(out):
            code = m.attempt_watch(self.task, interval=1, duration=5)
        self.assertEqual(0, code)
        self.assertIn("INTERROMPIDA r1", out.getvalue())
        self.assertIn("nenhuma tentativa running", out.getvalue())

    def test_watch_stops_at_duration_with_running_and_says_so(self):
        self.start()
        out = io.StringIO()
        with redirect_stdout(out):
            m.attempt_watch(self.task, interval=1, duration=1)
        self.assertIn("duração esgotada", out.getvalue())
        self.assertEqual("running", self.state()["attempts"]["r1"]["status"])

    def test_ping_refreshes_signal(self):
        self.start()
        self.stale()
        self.quiet(m.attempt_ping, self.task, "r1")
        out = io.StringIO()
        with redirect_stdout(out):
            m.attempt_sweep(self.task)
        self.assertIn("INTERROMPIDAS nenhuma", out.getvalue())

    def test_interrupted_job_needs_explicit_resume_decision(self):
        self.start()
        self.quiet(m.attempt_interrupt, self.task, "r1", "limite de 5h", 123456)
        with self.assertRaisesRegex(m.Invalid, "interrompida do mesmo trabalho"):
            m.attempt_start(self.task, "r2", "agent", "package.md", "report.md", category="padrao")
        self.quiet(m.attempt_start, self.task, "r2", "agent", "package.md", "report.md", resume="r1", category="padrao")
        st = self.state()
        self.assertEqual("r2", st["attempts"]["r1"]["resolved_by"])
        self.assertEqual(123456, st["attempts"]["r1"]["interruption"]["tokens_spent"])
        self.assertEqual("r1", st["attempts"]["r2"]["resumes"])

    def test_resume_rejects_attempt_that_was_not_interrupted(self):
        self.start()
        with self.assertRaisesRegex(m.Invalid, "running sobreposta"):
            m.attempt_start(self.task, "r2", "agent", "package.md", "report.md", resume="r1", category="padrao")
        (self.task / "p2.md").write_text("other")
        with self.assertRaisesRegex(m.Invalid, "interrompida e sem conclusão"):
            m.attempt_start(self.task, "r2", "other", "p2.md", "r2.md", resume="r1", category="padrao")

    def test_complete_report_of_interrupted_agent_is_accepted_and_recorded(self):
        self.start()
        self.quiet(m.attempt_interrupt, self.task, "r1", "limite de 5h")
        self.report("achados completos")
        self.complete()
        a = self.state()["attempts"]["r1"]
        self.assertEqual("concluido", a["status"])
        self.assertTrue(a["completed_after_interruption"])
        self.assertTrue(m.attempt_valid(self.task, self.state(), "r1"))

    def test_interrupted_report_without_final_marker_is_refused(self):
        self.start()
        self.quiet(m.attempt_interrupt, self.task, "r1", "limite de 5h")
        (self.task / "report.md").write_text("achados pela metade")
        with self.assertRaisesRegex(m.Invalid, "marcador final"):
            self.complete()

    def test_interrupt_requires_reason(self):
        self.start()
        with self.assertRaisesRegex(m.Invalid, "motivo"):
            m.attempt_interrupt(self.task, "r1", " ")

    def test_stage_interrupted_needs_reason_and_is_resume_point(self):
        with self.assertRaisesRegex(m.Invalid, "exige motivo"):
            m.mark(self.task, "6", "interrompida", [])
        self.quiet(m.mark, self.task, "6", "interrompida: limite de 5h", [])
        st = self.state()
        self.assertEqual("interrompida: limite de 5h", st["stages"]["6"]["status"])
        self.assertFalse(m.stage_valid(self.task, st, st["stages"]["6"]))

    def test_model_and_category_recorded_and_invalid_category_refused(self):
        (self.task / "package.md").write_text("instructions")
        with self.assertRaisesRegex(m.Invalid, "categoria inválida"):
            m.attempt_start(self.task, "r1", "agent", "package.md", "report.md", category="barato")
        self.quiet(m.attempt_start, self.task, "r1", "agent", "package.md", "report.md",
                   model="claude-fable-5-2", category="profundo", context_tokens=40000)
        a = self.state()["attempts"]["r1"]
        self.assertEqual(("fable", "profundo", "xhigh", 40000),
                         (a["model"], a["model_category"], a["effort"], a["inherited_context_tokens"]))
        self.report("ok")
        self.quiet(m.attempt_complete, self.task, "r1", "concluido", ["report.md"], "passou",
                   real_model="claude-fable", tokens=9000)
        self.assertEqual("claude-fable", self.state()["attempts"]["r1"]["model_real"])

    def test_category_required_and_script_opens_no_agent(self):
        (self.task / "package.md").write_text("instructions")
        with self.assertRaisesRegex(m.Invalid, "categoria obrigatória"):
            m.attempt_start(self.task, "r1", "agent", "package.md", "report.md")
        with self.assertRaisesRegex(m.Invalid, "script não abre agente"):
            m.attempt_start(self.task, "r1", "agent", "package.md", "report.md", category="script")
        self.assertFalse((self.task / "estado.json").exists())

    def test_model_comes_from_category_unless_justified(self):
        (self.task / "package.md").write_text("instructions")
        self.quiet(m.attempt_start, self.task, "r1", "agent", "package.md", "report.md", category="rapido")
        self.assertEqual(("haiku", "low"), (self.state()["attempts"]["r1"]["model"], self.state()["attempts"]["r1"]["effort"]))
        with self.assertRaisesRegex(m.Invalid, "pede o modelo opus, não sonnet"):
            m.attempt_start(self.task, "r2", "a2", "package.md", "r2.md", model="claude-sonnet-5-5", category="forte")
        self.quiet(m.attempt_start, self.task, "r2", "a2", "package.md", "r2.md", model="opus", category="profundo",
                   fora_da_categoria="Fable indisponível em 2026-12-16")
        a = self.state()["attempts"]["r2"]
        self.assertEqual(("opus", "Fable indisponível em 2026-12-16"), (a["model"], a["fora_da_categoria"]))

    def test_real_model_must_match_registered_family(self):
        (self.task / "package.md").write_text("instructions")
        self.quiet(m.attempt_start, self.task, "r1", "agent", "package.md", "report.md", category="padrao")
        self.report("ok")
        with self.assertRaisesRegex(m.Invalid, "difere do registrado"):
            m.attempt_complete(self.task, "r1", "concluido", ["report.md"], "passou", real_model="claude-opus-5-5")
        self.assertIsNone(self.state()["attempts"]["r1"]["terminal"])
        self.quiet(m.attempt_complete, self.task, "r1", "concluido", ["report.md"], "passou",
                   real_model="claude-sonnet-5-5")
        self.assertEqual("concluido", self.state()["attempts"]["r1"]["status"])

    def test_context_above_limit_refused_unless_justified(self):
        (self.task / "package.md").write_text("instructions")
        with self.assertRaisesRegex(m.Invalid, "acima de 150000"):
            m.attempt_start(self.task, "r1", "agent", "package.md", "report.md", context_tokens=200000, category="padrao")
        self.assertNotIn("r1", (self.state()["attempts"] if (self.task / "estado.json").exists() else {}))
        self.quiet(m.attempt_start, self.task, "r1", "agent", "package.md", "report.md",
                   context_tokens=200000, above_limit="não dá para dividir: um só arquivo", category="padrao")
        self.assertEqual("não dá para dividir: um só arquivo", self.state()["attempts"]["r1"]["above_limit_reason"])

    def test_parallel_limit_counts_running_attempts(self):
        for i in range(m.MAX_PARALLEL):
            (self.task / ("p%d.md" % i)).write_text("pacote %d" % i)
            self.quiet(m.attempt_start, self.task, "a%d" % i, "ag%d" % i, "p%d.md" % i, "r%d.md" % i, category="padrao")
        (self.task / "px.md").write_text("pacote x")
        with self.assertRaisesRegex(m.Invalid, "limite"):
            m.attempt_start(self.task, "ax", "agx", "px.md", "rx.md", category="padrao")

    def test_usage_snapshots_produce_delta_and_never_zero_missing_fields(self):
        self.quiet(m.usage, self.task, "antes", {"input": 100, "output": 50, "cache_read": 1000, "cache_write": None},
                   "fable", "usage da sessão")
        out = io.StringIO()
        with redirect_stdout(out):
            m.usage(self.task, "depois", {"input": 400, "output": 90, "cache_read": 5000, "cache_write": None},
                    "fable", "usage da sessão")
        d = self.state()["usage"]["delta"]
        self.assertEqual((300, 40, 4000), (d["input"], d["output"], d["cache_read"]))
        self.assertNotIn("cache_write", d)
        self.assertIn("FECHAMENTO", out.getvalue())

    def test_usage_requires_source_and_a_number(self):
        with self.assertRaisesRegex(m.Invalid, "--fonte"):
            m.usage(self.task, "antes", {"input": 1}, None, "")
        with self.assertRaisesRegex(m.Invalid, "ao menos um número"):
            m.usage(self.task, "antes", {"input": None}, None, "x")

    def test_retroactive_stage_marks_legacy_work_done_outside_state(self):
        self.start()
        (self.task / "plano.md").write_text("plano feito antes do estado existir")
        with self.assertRaisesRegex(m.Invalid, "--retroativa"):
            m.mark(self.task, "3", "feita", ["plano.md"], attempt="r1", retroactive=True)
        with self.assertRaisesRegex(m.Invalid, "--evidence"):
            m.mark(self.task, "3", "feita", ["plano.md"], retroactive=True)
        self.quiet(m.mark, self.task, "3", "feita", ["plano.md"], evidence="feito na sessão de 09/11, ver registro.md",
                   retroactive=True)
        st = self.state()
        self.assertEqual("retroativa", st["stages"]["3"]["proof"]["kind"])
        self.assertTrue(m.stage_valid(self.task, st, st["stages"]["3"]))
        out = io.StringIO()
        with redirect_stdout(out):
            m.check(self.task)
        self.assertIn("RETROATIVA", out.getvalue())
        (self.task / "plano.md").write_text("mudou")
        self.assertFalse(m.stage_valid(self.task, self.state(), self.state()["stages"]["3"]))

    def test_check_warns_when_attempts_exist_but_stage_zero_pending(self):
        self.start()
        out = io.StringIO()
        with redirect_stdout(out):
            m.check(self.task)
        self.assertIn("etapa 0 está pendente", out.getvalue())

if __name__ == "__main__":
    unittest.main()
