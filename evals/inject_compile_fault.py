"""Inject one compiler fault into a disposable run to exercise the repair loop."""
import sys
from pathlib import Path
import unity_workbench.cli as cli

verify = cli._verify
injected = False

def verify_with_fault(unity, operations, checks):
    global injected
    marker = unity.workspace.artifacts / "fault-injection.txt"
    if not injected:
        injected = True
        fault = unity.workspace.project / "Assets/Scripts/InjectedCompileFault.cs"
        with fault.open("x", encoding="utf-8") as file:
            file.write("public class InjectedCompileFault { public int value = ; }\n")
        marker.write_text("Inserted a syntax error into the run copy once, after the first edit and before Unity.\n")
        print("Evaluation: injected a controlled syntax error into the run copy.", flush=True)
    return verify(unity, operations, checks)

cli._verify = verify_with_fault
sys.exit(cli.main())
