import os
import shutil
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHIM = os.path.join(ROOT, "src", "bin", "pxcore-mcp")


def test_shim_resolves_vendor_when_relocated(tmp_path):
    # A relocated plugin root: <root>/bin/pxcore-mcp + <root>/vendor. The shim must resolve
    # its own vendor dir with no env var (Codex has no plugin-root interpolation).
    (tmp_path / "bin").mkdir()
    (tmp_path / "vendor").mkdir()
    dest = tmp_path / "bin" / "pxcore-mcp"
    shutil.copy(SHIM, dest)
    os.chmod(dest, 0o755)
    out = subprocess.run([str(dest), "--print-pythonpath"], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    assert str(tmp_path / "vendor") in out.stdout.strip()
