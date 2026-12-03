import {
  AccessoriesCategoryIcon,
  AllCategoryIcon,
  BagsCategoryIcon,
  BottomsCategoryIcon,
  DressCategoryIcon,
  MenCategoryIcon,
  ShoesCategoryIcon,
  TopsCategoryIcon,
  WomenCategoryIcon,
} from './CategoryIcons.jsx';

/**
 * Drawings for the icon names stored in the catalogue configuration (product_groups.icon,
 * catalog_categories.icon). The database picks the name; an unknown name gets the tops icon.
 */
const ICONS = {
  top: TopsCategoryIcon,
  dress: DressCategoryIcon,
  bottom: BottomsCategoryIcon,
  shoe: ShoesCategoryIcon,
  bag: BagsCategoryIcon,
  accessory: AccessoriesCategoryIcon,
  all: AllCategoryIcon,
  men: MenCategoryIcon,
  women: WomenCategoryIcon,
};

export const iconFor = (name) => ICONS[name] ?? TopsCategoryIcon;
