import React from 'react';
import { Mic, MicOff, Settings2, Circle, Download, Video, VideoOff, FileVideo } from 'lucide-react';
interface ControlBarProps {
  isRecording: boolean;
  onToggleMic: () => void;
  onOpenSettings: () => void;
  isDemoRecording: boolean;
  recordingUrl: string | null;
  onToggleDemoRecord: () => void;
  isVideoRecording: boolean;
  videoUrl: string | null;
  onToggleVideoRecord: () => void;
}

export const ControlBar: React.FC<ControlBarProps> = ({
  isRecording,
  onToggleMic,
  onOpenSettings,
  isDemoRecording,
  recordingUrl,
  onToggleDemoRecord,
  isVideoRecording,
  videoUrl,
  onToggleVideoRecord,
}) => {
  return (
    <div className="flex flex-col items-center gap-3 w-full max-w-xl mx-auto px-4 pb-6">
      {/* Main Floating Pill Dock */}
      <div className="flex items-center gap-4 bg-vibe-card/90 backdrop-blur-xl px-5 py-3 rounded-full border border-vibe-border shadow-2xl">
        {/* Screen Video Recording (display + mic + AI voice) */}
        <button
          onClick={onToggleVideoRecord}
          title={isVideoRecording ? 'Stop video recording' : 'Record screen video (with mic + AI voice)'}
          className={`p-3 rounded-full transition-all ${
            isVideoRecording
              ? 'text-rose-400 bg-rose-500/15 hover:bg-rose-500/25'
              : 'text-slate-300 hover:text-rose-400 hover:bg-white/10'
          }`}
        >
          {isVideoRecording ? <VideoOff className="w-5 h-5" /> : <Video className="w-5 h-5" />}
        </button>

        {videoUrl && (
          <a
            href={videoUrl}
            download="open-dessa-demo.webm"
            title="Download video recording"
            className="p-3 rounded-full text-vibe-green hover:bg-vibe-green/10 transition-all"
          >
            <FileVideo className="w-5 h-5" />
          </a>
        )}

        {/* Primary Microphone Button */}
        <button
          onClick={onToggleMic}
          title={isRecording ? 'Stop microphone' : 'Start microphone — tap to talk'}
          className={`relative p-5 rounded-full shadow-2xl transition-all duration-300 flex items-center justify-center active:scale-95 ${
            isRecording
              ? 'bg-rose-500 text-white shadow-rose-500/50 hover:bg-rose-600'
              : 'bg-vibe-green text-black shadow-vibe-green/40 hover:bg-emerald-400'
          }`}
        >
          {isRecording && (
            <span className="absolute inset-0 rounded-full animate-ping bg-rose-500 opacity-40"></span>
          )}
          {isRecording ? <Mic className="w-6 h-6" /> : <MicOff className="w-6 h-6" />}
        </button>

        {/* Demo Recording (mixed mic + AI WAV, recorded server-side) */}
        <button
          onClick={onToggleDemoRecord}
          title={isDemoRecording ? 'Stop recording' : 'Record demo (mic + AI voice)'}
          className={`p-3 rounded-full transition-all ${
            isDemoRecording
              ? 'text-rose-400 bg-rose-500/15 hover:bg-rose-500/25'
              : 'text-slate-300 hover:text-rose-400 hover:bg-white/10'
          }`}
        >
          <Circle className={`w-5 h-5 ${isDemoRecording ? 'fill-current animate-pulse' : ''}`} />
        </button>

        {recordingUrl && (
          <a
            href={recordingUrl}
            download="open-dessa-demo.wav"
            title="Download demo recording"
            className="p-3 rounded-full text-vibe-green hover:bg-vibe-green/10 transition-all"
          >
            <Download className="w-5 h-5" />
          </a>
        )}

        <div className="h-6 w-px bg-white/10" />

        {/* Settings Button */}
        <button
          onClick={onOpenSettings}
          title="Voice Settings"
          className="p-3 rounded-full text-slate-300 hover:text-white hover:bg-white/10 transition-all"
        >
          <Settings2 className="w-5 h-5" />
        </button>
      </div>
    </div>
  );
};
