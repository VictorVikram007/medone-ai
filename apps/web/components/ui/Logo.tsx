import React from 'react';

// The Medone AI mark (bridge M + cross). One source file: public/logo.svg,
// which is also the favicon and the source of the Android launcher icons.
export const Logo: React.FC<{ size?: number }> = ({ size = 30 }) => (
    <img src="/logo.svg" alt="" width={size} height={size} style={{ display: 'block', flex: 'none' }} />
);
