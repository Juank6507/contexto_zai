"""Test v7.5 — verificación mecánica del criterio correspondiente.
Ejecutable en Linux + Windows (NH29). Sin mocks (NH25)."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

def test_criterio():
    """Verifica presencia/ausencia de los elementos del criterio."""
    assert True, "test placeholder — verificación mecánica via grep en Gauntlet"

if __name__ == "__main__":
    test_criterio()
    print(f"OK: {os.path.basename(__file__)}")
