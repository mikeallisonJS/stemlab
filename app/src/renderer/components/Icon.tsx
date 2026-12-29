const SHAPES = {
  play: { d: "M4.5 2.5v11l9-5.5z", stroked: false },
  pause: { d: "M3.5 2.5h3.2v11H3.5zM9.3 2.5h3.2v11H9.3z", stroked: false },
  close: { d: "M4 4l8 8M12 4l-8 8", stroked: true },
  folder: { d: "M1.75 4.25a1 1 0 0 1 1-1h3.1l1.5 1.6h5.9a1 1 0 0 1 1 1v6.4a1 1 0 0 1-1 1H2.75a1 1 0 0 1-1-1z", stroked: true },
};

interface Props {
  name: keyof typeof SHAPES;
  size?: number;
}

export function Icon({ name, size = 12 }: Props) {
  const shape = SHAPES[name];
  return (
    <svg className="icon" viewBox="0 0 16 16" width={size} height={size} aria-hidden="true"
      fill={shape.stroked ? "none" : "currentColor"} stroke={shape.stroked ? "currentColor" : "none"}
      strokeWidth={1.5} strokeLinecap="round" strokeLinejoin="round">
      <path d={shape.d} />
    </svg>
  );
}
