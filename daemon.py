"""The plugin's start and stop: a job that was running when Sapphire stopped goes on when she is back."""
from plugins.musicvideo import jobs, setup


def start(plugin_loader, settings):
    try: jobs.resume()
    except Exception: pass
    try: setup.resume()
    except Exception: pass


def stop():
    jobs.shutdown()
    setup.stop_download(keep=True)
