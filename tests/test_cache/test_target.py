"""Tests for target triple detection and resolution."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from headerkit._target import (
    _is_musl_linux,
    detect_process_triple,
    normalize_triple,
    resolve_target,
    short_target,
)


class TestDetectProcessTriple:
    """Tests for detect_process_triple()."""

    def test_returns_string(self) -> None:
        result = detect_process_triple()
        assert isinstance(result, str)
        assert len(result) > 0

    def test_has_at_least_3_components(self) -> None:
        result = detect_process_triple()
        assert len(result.split("-")) >= 3

    def test_host_gnu_type_used_on_posix(self) -> None:
        """HOST_GNU_TYPE is the primary signal on POSIX."""
        with patch(
            "headerkit._target.sysconfig.get_config_var",
            return_value="x86_64-pc-linux-gnu",
        ):
            result = detect_process_triple()
            assert result == "x86_64-pc-linux-gnu"

    def test_host_gnu_type_lowercased(self) -> None:
        with patch(
            "headerkit._target.sysconfig.get_config_var",
            return_value="X86_64-PC-LINUX-GNU",
        ):
            result = detect_process_triple()
            assert result == "x86_64-pc-linux-gnu"

    def test_host_gnu_type_darwin(self) -> None:
        with patch(
            "headerkit._target.sysconfig.get_config_var",
            return_value="aarch64-apple-darwin",
        ):
            result = detect_process_triple()
            assert result == "aarch64-apple-darwin"

    def test_android_unversioned_host_uses_clang_target(self) -> None:
        with (
            patch(
                "headerkit._target.sysconfig.get_config_var",
                return_value="aarch64-unknown-linux-android",
            ),
            patch("headerkit._target.shutil.which", return_value="/usr/bin/clang"),
            patch(
                "headerkit._target.subprocess.run",
                return_value=type(
                    "CompletedProcess",
                    (),
                    {"returncode": 0, "stdout": "aarch64-unknown-linux-android24\n"},
                )(),
            ),
        ):
            result = detect_process_triple()
            assert result == "aarch64-unknown-linux-android24"

    def test_android_unversioned_host_falls_back_without_clang(self) -> None:
        with (
            patch(
                "headerkit._target.sysconfig.get_config_var",
                return_value="aarch64-unknown-linux-android",
            ),
            patch("headerkit._target.shutil.which", return_value=None),
        ):
            result = detect_process_triple()
            assert result == "aarch64-unknown-linux-android"

    def test_host_gnu_type_freebsd_with_version(self) -> None:
        with patch(
            "headerkit._target.sysconfig.get_config_var",
            return_value="x86_64-unknown-freebsd14.0",
        ):
            result = detect_process_triple()
            assert result == "x86_64-unknown-freebsd14.0"

    def test_windows_win_amd64(self) -> None:
        with (
            patch("headerkit._target.sysconfig.get_config_var", return_value=None),
            patch("headerkit._target.sysconfig.get_platform", return_value="win-amd64"),
        ):
            result = detect_process_triple()
            assert result == "x86_64-pc-windows-msvc"

    def test_windows_win32(self) -> None:
        with (
            patch("headerkit._target.sysconfig.get_config_var", return_value=None),
            patch("headerkit._target.sysconfig.get_platform", return_value="win32"),
        ):
            result = detect_process_triple()
            assert result == "i686-pc-windows-msvc"

    def test_windows_win_arm64(self) -> None:
        with (
            patch("headerkit._target.sysconfig.get_config_var", return_value=None),
            patch("headerkit._target.sysconfig.get_platform", return_value="win-arm64"),
        ):
            result = detect_process_triple()
            assert result == "aarch64-pc-windows-msvc"

    def test_fallback_when_no_host_gnu_type_and_not_windows(self) -> None:
        """Falls back to platform.machine() when HOST_GNU_TYPE is None."""
        with (
            patch("headerkit._target.sysconfig.get_config_var", return_value=None),
            patch("headerkit._target.sysconfig.get_platform", return_value="unknown"),
            patch("headerkit._target.platform_mod.machine", return_value="x86_64"),
            patch("headerkit._target.sys") as mock_sys,
        ):
            mock_sys.platform = "linux"
            result = detect_process_triple()
            assert result == "x86_64-unknown-linux"


class TestMuslDetection:
    """Tests for _is_musl_linux() and musl correction in detect_process_triple."""

    def test_glibc_returns_false(self) -> None:
        """glibc responds to CS_GNU_LIBC_VERSION, so _is_musl_linux is False."""
        with (
            patch("headerkit._target.sys") as mock_sys,
            patch("headerkit._target.os.confstr", create=True, return_value="glibc 2.35"),
        ):
            mock_sys.platform = "linux"
            assert _is_musl_linux() is False

    def test_musl_returns_true(self) -> None:
        """musl raises ValueError for CS_GNU_LIBC_VERSION."""
        with (
            patch("headerkit._target.sys") as mock_sys,
            patch("headerkit._target.os.confstr", create=True, side_effect=ValueError),
        ):
            mock_sys.platform = "linux"
            assert _is_musl_linux() is True

    def test_musl_oserror_returns_true(self) -> None:
        """Some musl builds raise OSError instead of ValueError."""
        with (
            patch("headerkit._target.sys") as mock_sys,
            patch("headerkit._target.os.confstr", create=True, side_effect=OSError),
        ):
            mock_sys.platform = "linux"
            assert _is_musl_linux() is True

    def test_non_linux_returns_false(self) -> None:
        with patch("headerkit._target.sys") as mock_sys:
            mock_sys.platform = "darwin"
            assert _is_musl_linux() is False

    def test_no_confstr_returns_false(self) -> None:
        """If os.confstr is not available (Windows), assume not musl."""
        with (
            patch("headerkit._target.sys") as mock_sys,
            patch("headerkit._target.os.confstr", create=True, side_effect=AttributeError),
        ):
            mock_sys.platform = "linux"
            assert _is_musl_linux() is False

    def test_detect_corrects_gnu_to_musl(self) -> None:
        """detect_process_triple corrects linux-gnu to linux-musl on musl systems."""
        with (
            patch(
                "headerkit._target.sysconfig.get_config_var",
                return_value="x86_64-pc-linux-gnu",
            ),
            patch("headerkit._target._is_musl_linux", return_value=True),
        ):
            result = detect_process_triple()
            assert result == "x86_64-pc-linux-musl"

    def test_detect_keeps_gnu_on_glibc(self) -> None:
        """detect_process_triple keeps linux-gnu on glibc systems."""
        with (
            patch(
                "headerkit._target.sysconfig.get_config_var",
                return_value="x86_64-pc-linux-gnu",
            ),
            patch("headerkit._target._is_musl_linux", return_value=False),
        ):
            result = detect_process_triple()
            assert result == "x86_64-pc-linux-gnu"

    def test_detect_already_musl_not_double_corrected(self) -> None:
        """If HOST_GNU_TYPE already says musl (3.13+), don't double-correct."""
        with patch(
            "headerkit._target.sysconfig.get_config_var",
            return_value="x86_64-pc-linux-musl",
        ):
            result = detect_process_triple()
            assert result == "x86_64-pc-linux-musl"


class TestNormalizeTriple:
    """Tests for normalize_triple()."""

    def test_lowercases(self) -> None:
        assert normalize_triple("X86_64-PC-LINUX-GNU") == "x86_64-pc-linux-gnu"

    def test_preserves_arch_as_given(self) -> None:
        """User must provide canonical arch names; no aliases."""
        assert normalize_triple("arm64-apple-darwin") == "arm64-apple-darwin"
        assert normalize_triple("aarch64-apple-darwin") == "aarch64-apple-darwin"

    def test_inserts_unknown_vendor(self) -> None:
        assert normalize_triple("x86_64-linux-gnu") == "x86_64-unknown-linux-gnu"

    def test_keeps_known_vendor(self) -> None:
        assert normalize_triple("x86_64-pc-linux-gnu") == "x86_64-pc-linux-gnu"

    def test_rejects_single_component(self) -> None:
        with pytest.raises(ValueError, match="at least 3"):
            normalize_triple("x86_64")

    def test_rejects_two_components(self) -> None:
        with pytest.raises(ValueError, match="at least 3"):
            normalize_triple("x86_64-linux")

    def test_accepts_three_components(self) -> None:
        assert normalize_triple("x86_64-apple-darwin") == "x86_64-apple-darwin"

    def test_accepts_four_components(self) -> None:
        assert normalize_triple("x86_64-unknown-linux-gnu") == "x86_64-unknown-linux-gnu"


class TestResolveTarget:
    """Tests for resolve_target()."""

    def test_kwarg_wins(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("HEADERKIT_TARGET", "aarch64-apple-darwin")
        result = resolve_target(target="x86_64-pc-linux-gnu")
        assert result == "x86_64-pc-linux-gnu"

    def test_env_var(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("HEADERKIT_TARGET", "aarch64-apple-darwin")
        result = resolve_target()
        assert result == "aarch64-apple-darwin"

    def test_env_var_not_set_falls_through(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv("HEADERKIT_TARGET", raising=False)
        result = resolve_target()
        assert isinstance(result, str)
        assert len(result) > 0

    def test_kwarg_lowercased(self) -> None:
        """User-provided triples are lowercased."""
        result = resolve_target(target="X86_64-PC-LINUX-GNU")
        assert result == "x86_64-pc-linux-gnu"

    def test_env_var_lowercased(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("HEADERKIT_TARGET", "X86_64-PC-LINUX-GNU")
        result = resolve_target()
        assert result == "x86_64-pc-linux-gnu"


class TestShortTarget:
    """Tests for short_target()."""

    def test_linux(self) -> None:
        assert short_target("x86_64-pc-linux-gnu") == "x86_64-linux"

    def test_darwin(self) -> None:
        assert short_target("aarch64-apple-darwin") == "aarch64-darwin"

    def test_windows(self) -> None:
        assert short_target("x86_64-pc-windows-msvc") == "x86_64-windows"

    def test_freebsd(self) -> None:
        assert short_target("x86_64-unknown-freebsd") == "x86_64-freebsd"

    def test_four_component(self) -> None:
        assert short_target("armv7-unknown-linux-gnueabihf") == "armv7-linux"

    def test_darwin_versioned(self) -> None:
        assert short_target("aarch64-apple-darwin25.3.0") == "aarch64-darwin"

    def test_musl(self) -> None:
        assert short_target("x86_64-pc-linux-musl") == "x86_64-linux"

    def test_freebsd_versioned(self) -> None:
        assert short_target("x86_64-unknown-freebsd14.0") == "x86_64-freebsd"

    def test_three_component_no_vendor(self) -> None:
        """3-component triple like x86_64-linux-gnu (no vendor)."""
        assert short_target("x86_64-linux-gnu") == "x86_64-linux"

    def test_three_component_darwin(self) -> None:
        """3-component triple like aarch64-apple-darwin."""
        assert short_target("aarch64-apple-darwin") == "aarch64-darwin"


class TestTargetTriple:
    """Tests for structured TargetTriple dataclass and parsing."""

    def test_parse_four_component(self) -> None:
        from headerkit._target import TargetTriple, parse_triple

        triple = parse_triple("x86_64-pc-linux-gnu")
        assert isinstance(triple, TargetTriple)
        assert triple.arch == "x86_64"
        assert triple.vendor == "pc"
        assert triple.os == "linux"
        assert triple.env == "gnu"
        assert str(triple) == "x86_64-pc-linux-gnu"

    def test_parse_three_component(self) -> None:
        from headerkit._target import parse_triple

        triple = parse_triple("aarch64-apple-darwin")
        assert triple.arch == "aarch64"
        assert triple.vendor == "apple"
        assert triple.os == "darwin"
        assert triple.env is None
        assert str(triple) == "aarch64-apple-darwin"

    def test_parse_shorthand_linux(self) -> None:
        from headerkit._target import parse_triple

        triple = parse_triple("x86_64-linux")
        assert triple.arch == "x86_64"
        assert triple.vendor == "unknown"
        assert triple.os == "linux"
        assert triple.env == "gnu"
        assert str(triple) == "x86_64-unknown-linux-gnu"

    def test_parse_shorthand_darwin(self) -> None:
        from headerkit._target import parse_triple

        triple = parse_triple("aarch64-darwin")
        assert triple.arch == "aarch64"
        assert triple.vendor == "apple"
        assert triple.os == "darwin"
        assert str(triple) == "aarch64-apple-darwin"

    def test_parse_shorthand_windows(self) -> None:
        from headerkit._target import parse_triple

        triple = parse_triple("x86_64-windows")
        assert triple.arch == "x86_64"
        assert triple.vendor == "pc"
        assert triple.os == "windows"
        assert triple.env == "msvc"
        assert str(triple) == "x86_64-pc-windows-msvc"

    def test_parse_shorthand_musl(self) -> None:
        from headerkit._target import parse_triple

        triple = parse_triple("x86_64-musl")
        assert triple.arch == "x86_64"
        assert triple.vendor == "unknown"
        assert triple.os == "linux"
        assert triple.env == "musl"
        assert str(triple) == "x86_64-unknown-linux-musl"

    def test_parse_wasm_wasi(self) -> None:
        from headerkit._target import parse_triple

        triple = parse_triple("wasm32-wasi")
        assert triple.arch == "wasm32"
        assert triple.vendor == "unknown"
        assert triple.os == "wasi"
        assert str(triple) == "wasm32-unknown-wasi"

    def test_parse_embedded(self) -> None:
        from headerkit._target import parse_triple

        triple = parse_triple("arm-none-eabi")
        assert triple.arch == "arm"
        assert triple.vendor == "none"
        assert triple.os == "none"
        assert triple.env == "eabi"
        assert triple.is_embedded is True

    def test_platform_predicates(self) -> None:
        from headerkit._target import parse_triple

        win = parse_triple("x86_64-pc-windows-msvc")
        assert win.is_windows is True
        assert win.is_linux is False
        assert win.is_darwin is False

        mac = parse_triple("aarch64-apple-darwin")
        assert mac.is_darwin is True
        assert mac.is_windows is False
        assert mac.is_linux is False

        linux = parse_triple("x86_64-pc-linux-gnu")
        assert linux.is_linux is True
        assert linux.is_musl is False

        musl = parse_triple("x86_64-unknown-linux-musl")
        assert musl.is_linux is True
        assert musl.is_musl is True

        arm_linux = parse_triple("arm-unknown-linux-gnueabi")
        assert arm_linux.is_linux is True
        assert arm_linux.is_embedded is False

        armv7_linux = parse_triple("armv7-unknown-linux-gnueabihf")
        assert armv7_linux.is_linux is True
        assert armv7_linux.is_embedded is False

        wasm = parse_triple("wasm32-unknown-wasi")
        assert wasm.is_wasm is True

    def test_pointer_width_and_bitness(self) -> None:
        from headerkit._target import parse_triple

        t64 = parse_triple("x86_64-pc-linux-gnu")
        assert t64.pointer_width == 8
        assert t64.is_64_bit is True
        assert t64.is_32_bit is False
        assert t64.is_16_bit is False

        t32 = parse_triple("i686-pc-windows-msvc")
        assert t32.pointer_width == 4
        assert t32.is_64_bit is False
        assert t32.is_32_bit is True
        assert t32.is_16_bit is False

        arm32 = parse_triple("armv7-unknown-linux-gnueabihf")
        assert arm32.pointer_width == 4
        assert arm32.is_32_bit is True
        assert arm32.is_16_bit is False

        wasm = parse_triple("wasm32-unknown-wasi")
        assert wasm.pointer_width == 4
        assert wasm.is_32_bit is True
        assert wasm.is_16_bit is False

        msp16 = parse_triple("msp430-none-elf")
        assert msp16.pointer_width == 2
        assert msp16.is_16_bit is True
        assert msp16.is_32_bit is False
        assert msp16.is_64_bit is False
        assert msp16.is_embedded is True

        avr16 = parse_triple("avr-none-unknown")
        assert avr16.pointer_width == 2
        assert avr16.is_16_bit is True


class TestCrossCompilerDetection:
    """Tests for cross-compiler environment variable auto-detection."""

    def test_cargo_build_target(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from headerkit._target import detect_cross_compiler_target

        monkeypatch.setenv("CARGO_BUILD_TARGET", "x86_64-unknown-linux-musl")
        assert detect_cross_compiler_target() == "x86_64-unknown-linux-musl"

    def test_llvm_target_triple(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from headerkit._target import detect_cross_compiler_target

        monkeypatch.delenv("CARGO_BUILD_TARGET", raising=False)
        monkeypatch.setenv("LLVM_TARGET_TRIPLE", "aarch64-unknown-linux-gnu")
        assert detect_cross_compiler_target() == "aarch64-unknown-linux-gnu"

    def test_cross_compile_prefix(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from headerkit._target import detect_cross_compiler_target

        monkeypatch.delenv("CARGO_BUILD_TARGET", raising=False)
        monkeypatch.delenv("LLVM_TARGET_TRIPLE", raising=False)
        monkeypatch.setenv("CROSS_COMPILE", "aarch64-linux-gnu-")
        assert detect_cross_compiler_target() == "aarch64-unknown-linux-gnu"

    def test_cc_cross_compiler(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from headerkit._target import detect_cross_compiler_target

        monkeypatch.delenv("CARGO_BUILD_TARGET", raising=False)
        monkeypatch.delenv("LLVM_TARGET_TRIPLE", raising=False)
        monkeypatch.delenv("CROSS_COMPILE", raising=False)
        monkeypatch.setenv("CC", "/usr/bin/aarch64-linux-gnu-gcc")
        assert detect_cross_compiler_target() == "aarch64-unknown-linux-gnu"

    def test_cc_cross_compiler_version_suffix_and_exe(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from headerkit._target import detect_cross_compiler_target

        monkeypatch.delenv("CARGO_BUILD_TARGET", raising=False)
        monkeypatch.delenv("LLVM_TARGET_TRIPLE", raising=False)
        monkeypatch.delenv("CROSS_COMPILE", raising=False)

        monkeypatch.setenv("CC", "/usr/bin/aarch64-linux-gnu-gcc-12")
        assert detect_cross_compiler_target() == "aarch64-unknown-linux-gnu"

        monkeypatch.setenv("CXX", "C:\\tools\\x86_64-w64-mingw32-g++.exe")
        monkeypatch.delenv("CC", raising=False)
        assert detect_cross_compiler_target() == "x86_64-w64-mingw32"

        monkeypatch.setenv("CC", "/usr/bin/aarch64-apple-darwin21.4-clang")
        assert detect_cross_compiler_target() == "aarch64-apple-darwin21.4"

    def test_resolve_target_uses_cross_detection(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv("HEADERKIT_TARGET", raising=False)
        monkeypatch.setenv("CARGO_BUILD_TARGET", "aarch64-unknown-linux-musl")
        assert resolve_target() == "aarch64-unknown-linux-musl"
