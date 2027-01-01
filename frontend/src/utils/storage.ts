// Local storage utility for managing user library data

export interface LibraryItem {
  id: string;
  type: 'movie' | 'series' | 'anime';
  title: string;
  poster: string;
  year?: number | string;
  rating?: number;
  watched: boolean;
  favorite: boolean;
  watchlist: boolean;
  timestamp: number;
}

export type InteractionAction = 'watched' | 'favorite' | 'watchlist';

// Dinamik storage key - kullanıcı ID'sine göre değişir
function getStorageKey(userId?: string): string {
  if (userId) {
    return `cinelog_user_library_${userId}`;
  }
  // Fallback - currentUser'dan ID'yi almaya çalış
  try {
    const currentUser = localStorage.getItem('currentUser');
    if (currentUser) {
      const user = JSON.parse(currentUser);
      return `cinelog_user_library_${user.id}`;
    }
  } catch (error) {
    console.error('Error parsing currentUser:', error);
  }
  return 'cinelog_user_library'; // Son fallback
}

/**
 * Get all items from localStorage
 */
function getStorageData(userId?: string): LibraryItem[] {
  try {
    const storageKey = getStorageKey(userId);
    const data = localStorage.getItem(storageKey);
    return data ? JSON.parse(data) : [];
  } catch (error) {
    console.error('Error reading from localStorage:', error);
    return [];
  }
}

/**
 * Save items to localStorage
 */
function setStorageData(items: LibraryItem[], userId?: string): void {
  try {
    const storageKey = getStorageKey(userId);
    localStorage.setItem(storageKey, JSON.stringify(items));
  } catch (error) {
    console.error('Error writing to localStorage:', error);
  }
}

/**
 * Toggle an interaction (watched/favorite/watchlist) for an item
 * Creates the item if it doesn't exist, or updates it if it does
 */
export function toggleInteraction(
  itemData: {
    id: string;
    type: 'movie' | 'series' | 'anime';
    title: string;
    poster: string;
    year?: number | string;
    rating?: number;
  },
  action: InteractionAction,
  userId?: string
): boolean {
  const items = getStorageData(userId);
  const existingIndex = items.findIndex((item) => item.id === itemData.id);

  if (existingIndex !== -1) {
    // Item exists - toggle the specific action
    const currentValue = items[existingIndex][action];
    items[existingIndex][action] = !currentValue;
    items[existingIndex].timestamp = Date.now();

    // If all interactions are false, remove the item
    if (!items[existingIndex].watched &&
      !items[existingIndex].favorite &&
      !items[existingIndex].watchlist) {
      items.splice(existingIndex, 1);
      setStorageData(items, userId);
      return false;
    }

    setStorageData(items, userId);
    return items[existingIndex][action];
  } else {
    // Item doesn't exist - create new item with the action set to true
    const newItem: LibraryItem = {
      ...itemData,
      watched: action === 'watched',
      favorite: action === 'favorite',
      watchlist: action === 'watchlist',
      timestamp: Date.now(),
    };
    items.push(newItem);
    setStorageData(items, userId);
    return true;
  }
}

/**
 * Get the status of a specific item
 */
export function getItemStatus(id: string, userId?: string): {
  isWatched: boolean;
  isFavorite: boolean;
  isWatchlist: boolean;
} {
  const items = getStorageData(userId);
  const item = items.find((item) => item.id === id);

  return {
    isWatched: item?.watched || false,
    isFavorite: item?.favorite || false,
    isWatchlist: item?.watchlist || false,
  };
}

/**
 * Get all items from user library
 */
export function getUserLibrary(userId?: string): LibraryItem[] {
  return getStorageData(userId);
}

/**
 * Get items filtered by interaction type
 */
export function getItemsByInteraction(action: InteractionAction, userId?: string): LibraryItem[] {
  const items = getStorageData(userId);
  return items.filter((item) => item[action] === true);
}

/**
 * Clear all library data for a specific user (useful for logout or reset)
 */
export function clearLibrary(userId?: string): void {
  const storageKey = getStorageKey(userId);
  localStorage.removeItem(storageKey);
}
