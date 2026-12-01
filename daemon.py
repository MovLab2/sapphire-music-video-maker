"""The plugin's start and stop: a job that was running when Sapphire stopped goes on when she is back."""
from plugins.musicvideo import jobs, setup
from plugins.musicvideo.engine import song


def start(plugin_loader, settings):
    try: song.sweep()                    # a song model that outlived the Sapphire before this one still holds the card
    except Exception: pass
    try: jobs.resume()
    except Exception: pass
    try: setup.resume()
    except Exception: pass


def stop():
    jobs.shutdown()
    setup.stop_download(keep=True)
