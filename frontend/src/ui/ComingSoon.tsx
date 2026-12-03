import { Icon, type IconName } from './Icon'

/** Placeholder for a page whose real content arrives in a later build step. */
export function ComingSoon({ icon, text }: { icon: IconName; text: string }) {
  return (
    <div className="coming-soon">
      <Icon name={icon} size={28} />
      <p>{text}</p>
    </div>
  )
}
