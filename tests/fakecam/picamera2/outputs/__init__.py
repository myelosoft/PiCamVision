"""Fake outputs (real constructor signatures) that write bytes to the file."""


class Output:
    def __init__(self, pts=None):
        self.recording = False

    def start(self):
        self.recording = True

    def stop(self):
        self.recording = False


class FileOutput(Output):
    def __init__(self, file=None, pts=None, split=None):
        super().__init__(pts=pts)
        self.file = file

    def write(self, data):
        with open(self.file, "ab") as f:
            f.write(data)


class PyavOutput(FileOutput):
    def __init__(self, output_name, format=None, pts=None, options=None):
        super().__init__(output_name, pts=pts)


class FfmpegOutput(FileOutput):
    def __init__(self, output_filename, audio=False, audio_device="default", audio_sync=-0.3,
                 audio_samplerate=48000, audio_codec="aac", audio_bitrate=128000, audio_filter=None, pts=None):
        super().__init__(output_filename, pts=pts)
