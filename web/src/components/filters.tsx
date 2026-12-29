import { useServices } from '../api/queries'
import { RANGES, type RangeKey } from '../lib/timeRange'
import { Field, Select } from './ui'

export function RangeSelect({
  value,
  onChange,
}: {
  value: RangeKey
  onChange: (value: string) => void
}) {
  return (
    <Field label="Time range">
      <Select
        value={value}
        onChange={(event) => {
          onChange(event.target.value)
        }}
      >
        {Object.entries(RANGES).map(([key, { label }]) => (
          <option key={key} value={key}>
            {label}
          </option>
        ))}
      </Select>
    </Field>
  )
}

export function ServiceSelect({
  value,
  onChange,
}: {
  value: string
  onChange: (value: string) => void
}) {
  const names = (useServices().data ?? []).map((service) => service.name)
  // Keep a service from the URL selectable even if it is not (or not yet) in the list.
  const options = value && !names.includes(value) ? [value, ...names] : names
  return (
    <Field label="Service">
      <Select
        value={value}
        onChange={(event) => {
          onChange(event.target.value)
        }}
      >
        <option value="">All services</option>
        {options.map((name) => (
          <option key={name}>{name}</option>
        ))}
      </Select>
    </Field>
  )
}
