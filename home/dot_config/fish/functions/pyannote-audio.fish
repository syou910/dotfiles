# TorchCodec 0.8 is compatible with FFmpeg 8. Keep the system FFmpeg for other tools.
function pyannote-audio --wraps pyannote-audio
    if test -d /opt/homebrew/opt/ffmpeg@8/lib
        set -fx DYLD_FALLBACK_LIBRARY_PATH /opt/homebrew/opt/ffmpeg@8/lib $DYLD_FALLBACK_LIBRARY_PATH
    end
    command pyannote-audio $argv
end
