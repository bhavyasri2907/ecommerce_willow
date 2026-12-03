import { useTaxonomy } from '../../features/products/useTaxonomy.js';
import { iconFor } from './iconRegistry.js';

/** Large outline drawings for clothing; other groups use their line icon. */
const DRAWINGS = {
  top: 'M35 8 L20 20 L8 34 L20 46 L30 38 L30 92 L70 92 L70 38 L80 46 L92 34 L80 20 L65 8 C65 8 58 16 50 16 C42 16 35 8 35 8 Z',
  bottom: 'M25 8 L75 8 L78 92 L58 92 L52 40 L48 40 L42 92 L22 92 Z',
  dress: 'M38 6 L38 18 L33 34 L67 34 L62 18 L62 6 M33 34 L18 94 L82 94 L67 34',
};

/**
 * Placeholder drawing for a product without a photo, chosen by its group's icon name
 * (product_groups.icon in the database).
 */
export default function Garment({ type, hex, size = '55%' }) {
  const { group } = useTaxonomy();
  const icon = group(type)?.icon ?? 'top';
  const stroke = hex || '#241F2E';
  const path = DRAWINGS[icon];
  if (!path) {
    const Icon = iconFor(icon);
    return (
      <span style={{ width: size, display: 'flex' }}>
        <Icon size="100%" color={stroke} />
      </span>
    );
  }
  return (
    <svg viewBox="0 0 100 100" fill="none" style={{ width: size, height: size }} xmlns="http://www.w3.org/2000/svg">
      <path d={path} stroke={stroke} strokeWidth="3" strokeLinejoin="round" strokeLinecap="round" />
    </svg>
  );
}
