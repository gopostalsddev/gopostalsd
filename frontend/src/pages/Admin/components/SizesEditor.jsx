import { Box, Button, IconButton, TextField, Typography } from '@mui/material';
import { Add as AddIcon, Delete as DeleteIcon } from '@mui/icons-material';

/**
 * Editor for a store-priced product's sizes. `rows` are
 * `{ id?, name, price }` where price is the text the admin typed; `id` is present for
 * sizes that already exist so the server updates them in place.
 */
export const emptySizeRow = () => ({ name: '', price: '' });

/** Returns an error message, or null when the rows can be sent to the server. */
export const validateSizeRows = (rows) => {
  if (!rows.length) return 'Add at least one size with a price.';
  const seen = new Set();
  for (const row of rows) {
    const name = row.name.trim();
    if (!name) return 'Every size needs a name.';
    if (seen.has(name.toLowerCase())) return `Size "${name}" is listed more than once.`;
    seen.add(name.toLowerCase());
    const price = Number(row.price);
    if (row.price === '' || !Number.isFinite(price) || price <= 0) {
      return `Size "${name}" needs a price greater than 0.`;
    }
  }
  return null;
};

export const sizeRowsToPayload = (rows) =>
  rows.map((row) => ({
    ...(row.id ? { id: row.id } : {}),
    name: row.name.trim(),
    price: String(row.price).trim(),
  }));

export const sizesToRows = (sizes = []) =>
  sizes.map((size) => ({ id: size.id, name: size.name, price: String(size.price) }));

const SizesEditor = ({ rows, onChange }) => {
  const update = (index, patch) =>
    onChange(rows.map((row, i) => (i === index ? { ...row, ...patch } : row)));

  return (
    <Box sx={{ mb: 2 }}>
      <Typography variant="subtitle2" sx={{ mb: 1 }}>
        Sizes and prices
      </Typography>
      {rows.map((row, index) => (
        <Box key={row.id ?? `new-${index}`} sx={{ display: 'flex', gap: 1, mb: 1, alignItems: 'center' }}>
          <TextField
            size="small"
            label="Size"
            value={row.name}
            onChange={(e) => update(index, { name: e.target.value })}
            slotProps={{ htmlInput: { maxLength: 100 } }}
            sx={{ flex: 2 }}
          />
          <TextField
            size="small"
            label="Price (USD)"
            type="number"
            value={row.price}
            onChange={(e) => update(index, { price: e.target.value })}
            slotProps={{ htmlInput: { min: 0.01, step: 0.01 } }}
            sx={{ flex: 1 }}
          />
          <IconButton
            aria-label={`Remove size ${row.name || index + 1}`}
            onClick={() => onChange(rows.filter((_, i) => i !== index))}
            disabled={rows.length === 1}
          >
            <DeleteIcon />
          </IconButton>
        </Box>
      ))}
      <Button size="small" startIcon={<AddIcon />} onClick={() => onChange([...rows, emptySizeRow()])}>
        Add size
      </Button>
    </Box>
  );
};

export default SizesEditor;
