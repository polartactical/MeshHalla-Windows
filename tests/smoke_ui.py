"""Optional interactive Tk smoke check on Windows; does not connect to BLE."""
import tempfile
import os
import time
from pathlib import Path
from meshhalla.app import App

def main():
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["LOCALAPPDATA"]=tmp
        app=App()
        try:
            app.worker.command("demo")
            end=time.monotonic()+10
            while time.monotonic()<end:
                app.update()
                if app.s.get("state")==5 and app.s.get("heardPackets"):break
                time.sleep(.05)
            assert app.s.get("demo") and app.s.get("state")==5
            for page in app.pages:
                app.show(page)
                app.update()
            app.geometry("960x660")
            app.show("Map");app.update()
            print("GUI smoke check passed")
        finally:
            app.worker.close();app.worker.thread.join(timeout=12)
            app.destroy()

if __name__=="__main__":main()
