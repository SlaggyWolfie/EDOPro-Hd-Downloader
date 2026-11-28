import sys

if __name__ == "__main__":
    sys.dont_write_bytecode = True

    from edopro_hd_downloader.main import run

    run()
