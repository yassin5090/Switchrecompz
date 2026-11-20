
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GENERATOR = ROOT / "ci" / "make_diagnostic_nro.py"


class DiagnosticNroTests(unittest.TestCase):

    def test_diagnostic_nro_contains_logging_and_sleep_loop(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "diagnostic.nro"

            subprocess.run(
                [sys.executable, str(GENERATOR), str(output)],
                check=True
            )

            data = output.read_bytes()

        self.assertEqual(data[0x10:0x14], b"NRO0")

        self.assertEqual(
            struct.unpack_from("<I", data, 0x18)[0],
            len(data)
        )

        for marker in (
            b"SWR_DIAG: START",
            b"SWR_DIAG: INTEGER_PASS",
            b"SWR_DIAG: SIMD_INSTRUCTIONS_EXECUTED",
            b"SWR_DIAG: HEARTBEAT",
            b"SWR_DIAG: INTEGER_FAIL",
        ):
            self.assertIn(marker, data)

        self.assertIn(
            struct.pack("<I", 0xD40004E1),
            data
        )  # SVC #0x27

        self.assertIn(
            struct.pack("<I", 0xD4000161),
            data
        )  # SVC #0x0B

        self.assertNotIn(
            struct.pack("<I", 0xD40000E1),
            data
        )  # No ExitProcess


if __name__ == "__main__":
    unittest.main()
