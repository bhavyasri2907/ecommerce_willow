import { Footprints, Gem, LayoutGrid, Shirt, ShoppingBag, User } from 'lucide-react';

/**
 * Drawings for the icon names stored in the catalogue configuration (product_groups.icon,
 * catalog_categories.icon). The database picks the name; an unknown name falls back to a shirt.
 */
const ICONS = {
  top: Shirt,
  dress: Shirt,
  bottom: Shirt,
  shoe: Footprints,
  bag: ShoppingBag,
  accessory: Gem,
  all: LayoutGrid,
  men: User,
  women: User,
};

export const iconFor = (name) => ICONS[name] ?? Shirt;
