
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
GENERATOR = ROOT / "ci" / "make_diagnostic_nro.py"


class DiagnosticNroTests(unittest.TestCase):

    def generate_nro(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "diagnostic.nro"

            subprocess.run(
                [
                    sys.executable,
                    str(GENERATOR),
                    str(output),
                ],
                check=True,
                capture_output=True,
                text=True,
            )

            return output.read_bytes()

    def get_text_instructions(self, data):
        return [
            struct.unpack_from("<I", data, offset)[0]
            for offset in range(0x80, 0x1000, 4)
        ]

    def test_nro_header_and_size(self):
        data = self.generate_nro()

        self.assertEqual(data[0x10:0x14], b"NRO0")

        self.assertEqual(
            struct.unpack_from("<I", data, 0x18)[0],
            len(data),
        )

        self.assertEqual(len(data), 0x3000)

    def test_nro_segment_layout(self):
        data = self.generate_nro()

        segments = struct.unpack_from("<IIIIII", data, 0x20)

        self.assertEqual(
            segments,
            (
                0,
                0x1000,
                0x1000,
                0x1000,
                0x2000,
                0x1000,
            ),
        )

    def test_diagnostic_messages_exist(self):
        data = self.generate_nro()

        markers = (
            b"SWR_DIAG: START\n",
            b"SWR_DIAG: INTEGER_PASS\n",
            b"SWR_DIAG: SIMD_INSTRUCTIONS_EXECUTED\n",
            b"SWR_DIAG: HEARTBEAT\n",
            b"SWR_DIAG: INTEGER_FAIL\n",
        )

        for marker in markers:
            with self.subTest(marker=marker):
                self.assertIn(marker, data)

    def test_integer_check_instructions(self):
        data = self.generate_nro()
        instructions = self.get_text_instructions(data)

        expected = (
            0xD2800502,  # MOVZ X2, #40
            0x91000842,  # ADD X2, X2, #2
            0xF100A85F,  # CMP X2, #42
        )

        for instruction in expected:
            with self.subTest(instruction=hex(instruction)):
                self.assertIn(instruction, instructions)

    def test_simd_instructions_exist(self):
        data = self.generate_nro()
        instructions = self.get_text_instructions(data)

        expected = (
            0x6F00E400,  # MOVI V0.2D, #0
            0x4E20D401,  # FADD V1.4S, V0.4S, V0.4S
        )

        for instruction in expected:
            with self.subTest(instruction=hex(instruction)):
                self.assertIn(instruction, instructions)

    def test_sleep_thread_duration_encoding(self):
        data = self.generate_nro()
        instructions = self.get_text_instructions(data)

        expected = (
            0xD2994000,  # MOVZ X0, #0xCA00
            0xF2A77340,  # MOVK X0, #0x3B9A, LSL #16
            0xD4000161,  # SVC #0x0B (SleepThread)
        )

        for instruction in expected:
            with self.subTest(instruction=hex(instruction)):
                self.assertIn(instruction, instructions)

    def test_debug_log_svc_exists(self):
        data = self.generate_nro()
        instructions = self.get_text_instructions(data)

        self.assertIn(
            0xD40004E1,
            instructions,
        )

    def test_conditional_branch_exists(self):
        data = self.generate_nro()
        instructions = self.get_text_instructions(data)

        self.assertTrue(
            any(
                (instruction & 0xFF00001F) == 0x54000001
                for instruction in instructions
            ),
            "Expected B.NE conditional branch was not found",
        )

    def test_no_exit_process_instruction(self):
        data = self.generate_nro()
        instructions = self.get_text_instructions(data)

        self.assertNotIn(
            0xD40000E1,
            instructions,
        )


if __name__ == "__main__":
    unittest.main()
