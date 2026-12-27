import React from 'react';
import { Logo } from '../ui/Logo';

/**
 * The two-font "Medone AI" wordmark for the premium-light system.
 * "Medic" in Hanken Grotesk, "AI" in Instrument Serif italic (violet).
 */
interface BrandProps {
    onClick?: () => void;
    className?: string;
}

export const Brand: React.FC<BrandProps> = ({ onClick, className }) => (
    <div
        className={`cd-brand ${className || ''}`}
        onClick={onClick}
        role={onClick ? 'button' : undefined}
        tabIndex={onClick ? 0 : undefined}
        onKeyDown={onClick ? (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onClick(); } } : undefined}
    >
        <Logo size={38} />
        <span className="cd-logo">
            Medone<span className="cd-script"> AI</span>
        </span>
    </div>
);
