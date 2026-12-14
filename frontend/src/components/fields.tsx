import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'

function Field({ name, label, type, defaultValue, required }: {
  name: string
  label: string
  type: 'date' | 'time'
  defaultValue: string
  required?: boolean
}) {
  return (
    <div className="grid min-w-0 gap-1.5">
      <Label htmlFor={name} className="text-xs text-muted-foreground">
        {label}
      </Label>
      {/* appearance-none: iPhones otherwise give the field its own width, wider than its
          column. The picker icon is left out where it would hide the year. */}
      <Input
        id={name}
        name={name}
        type={type}
        defaultValue={defaultValue}
        required={required}
        className="h-10 appearance-none dark:scheme-dark max-[359px]:[&::-webkit-calendar-picker-indicator]:hidden"
      />
    </div>
  )
}

export function DateFields({ dateFrom, dateTo }: { dateFrom: string; dateTo: string }) {
  return (
    <>
      <Field name="date_from" label="De la" type="date" defaultValue={dateFrom} required />
      <Field name="date_to" label="Până la" type="date" defaultValue={dateTo} required />
    </>
  )
}

export function TimeFields({ timeFrom, timeTo }: { timeFrom: string; timeTo: string }) {
  return (
    <>
      <Field name="time_from" label="Între orele" type="time" defaultValue={timeFrom} />
      <Field name="time_to" label="și" type="time" defaultValue={timeTo} />
    </>
  )
}
