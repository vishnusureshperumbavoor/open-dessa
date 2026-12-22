import React from 'react';
import { ColabStatus } from '../types/voice';
import { Cpu, CheckCircle2, Clock } from 'lucide-react';

interface ColabStatusBadgeProps {
  status: ColabStatus;
}

export const ColabStatusBadge: React.FC<ColabStatusBadgeProps> = ({ status }) => {
  const isCpu = status.gpu?.toLowerCase().includes('cpu');

  return (
    <div
      title={status.message}
      className="flex items-center gap-3 bg-vibe-card/90 backdrop-blur-md px-3.5 py-2 rounded-2xl border border-vibe-border shadow-lg"
    >
      <div className="flex items-center gap-2">
        {status.connected ? (
          <span className="relative flex h-2.5 w-2.5">
            <span className={`animate-ping absolute inline-flex h-full w-full rounded-full ${isCpu ? 'bg-amber-400' : 'bg-vibe-green'} opacity-75`}></span>
            <span className={`relative inline-flex rounded-full h-2.5 w-2.5 ${isCpu ? 'bg-amber-400' : 'bg-vibe-green'}`}></span>
          </span>
        ) : (
          <span className="h-2.5 w-2.5 rounded-full bg-slate-500"></span>
        )}

        <div className="flex flex-col">
          <div className="flex items-center gap-1.5 text-xs font-bold text-slate-200">
            <Cpu className={`w-3.5 h-3.5 ${isCpu ? 'text-amber-400' : 'text-vibe-cyan'}`} />
            <span>Engine: {status.gpu || 'JarvisLabs GPU'}</span>
          </div>
          <div className="flex items-center gap-2 text-[10px] text-slate-400 font-mono max-w-[320px] truncate">
            <span>
              {status.connected
                ? status.message || 'Moshi Ready'
                : status.message || 'Connecting to JarvisLabs GPU…'}
            </span>
            {status.verifiedAt && (
              <span className="inline-flex items-center gap-1 text-[9px] text-emerald-400 bg-emerald-500/10 px-1.5 py-0.5 rounded border border-emerald-500/20">
                <Clock className="w-2.5 h-2.5" />
                <span>{status.verifiedAt}</span>
              </span>
            )}
          </div>
        </div>
      </div>

      <div className="h-5 w-px bg-white/10" />

      <div className={`flex items-center gap-1 text-[11px] font-medium px-2 py-1 rounded-lg border ${
        status.connected
          ? isCpu
            ? 'text-amber-300 bg-amber-400/10 border-amber-400/20'
            : 'text-vibe-green bg-vibe-green/10 border-vibe-green/20'
          : 'text-slate-400 bg-white/5 border-white/10'
      }`}>
        <CheckCircle2 className="w-3 h-3" />
        <span>{status.connected ? (isCpu ? 'CPU' : 'Active') : 'Offline'}</span>
      </div>
    </div>
  );
};
