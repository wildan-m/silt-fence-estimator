const NAMES = ['Place', 'Outline', 'Measure'];

export const Steps = ({ at }: { at: number }) => (
  <ol className="steps" aria-label="Steps of a new site">
    {NAMES.map((name, index) => (
      <li
        key={name}
        aria-current={index === at ? 'step' : undefined}
        className={index < at ? 'done' : undefined}
      >
        <span>{index + 1}</span> {name}
      </li>
    ))}
  </ol>
);
