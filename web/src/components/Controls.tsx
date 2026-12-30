import { type ComponentPropsWithRef, type ReactNode } from 'react'

type ButtonVariant = 'primary' | 'secondary' | 'ghost' | 'danger' | 'unstyled'
type ControlScale = 'sm' | 'md'

function classes(...values: Array<string | undefined | false>) {
  return values.filter(Boolean).join(' ')
}

export function Button({
  variant = 'secondary',
  scale = 'md',
  className,
  type = 'button',
  ...props
}: ComponentPropsWithRef<'button'> & { variant?: ButtonVariant; scale?: ControlScale }) {
  return <button {...props} type={type} className={classes('ui-button', `ui-button--${variant}`, `ui-button--${scale}`, className)} />
}

export function Input({ className, ...props }: ComponentPropsWithRef<'input'>) {
  return <input {...props} className={classes('ui-input', className)} />
}

export function Select({ className, scale = 'md', ...props }: ComponentPropsWithRef<'select'> & { scale?: ControlScale }) {
  return <select {...props} className={classes('ui-select', `ui-select--${scale}`, className)} />
}

export function FileButton({
  children,
  className,
  ...props
}: Omit<ComponentPropsWithRef<'input'>, 'type' | 'children'> & { children: ReactNode; className?: string }) {
  return (
    <label className={classes('upload-control ui-button ui-button--primary ui-button--md', className)}>
      {children}
      <Input {...props} type="file" />
    </label>
  )
}
