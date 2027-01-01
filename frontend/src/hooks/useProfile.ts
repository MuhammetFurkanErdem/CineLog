import { useState, useMemo, useEffect, useCallback } from "react";
import { useAuth, normalizeAuthUser } from "./useAuth";
import {
  movieService,
  socialService,
  userService,
  resolvePosterUrl,
  parseUtcDate,
} from "../utils/api";
import { toast } from "sonner";

export type TabType = "watched" | "favorites" | "watchlist" | "reviews";

export interface ProfileLibraryItem {
  id: string;
  filmId: number;
  tmdbId: number;
  type: "movie" | "series" | "anime";
  title: string;
  poster: string;
  year?: number;
  rating?: number;
  watched: boolean;
  favorite: boolean;
  watchlist: boolean;
  genres: string[];
  timestamp: number;
  review?: string;
}

export interface ProfileBadge {
  name: string;
  rarity: "legendary" | "rare" | "common";
}

interface FriendshipStatus {
  isFollowing: boolean;
  isFollower: boolean;
  isFriend: boolean;
  hasPendingSent: boolean;
  hasPendingReceived: boolean;
  pendingRequestId?: number | null;
}

interface UseProfileParams {
  userId?: string;
}

function mapBackendFilmToItem(film: any): ProfileLibraryItem {
  const mediaType: "movie" | "series" | "anime" =
    film.media_type === "series" || film.media_type === "anime"
      ? film.media_type
      : "movie";
  const prefix =
    mediaType === "series" ? "tv" : mediaType === "anime" ? "anime" : "movie";

  return {
    id: `${prefix}-${film.tmdb_id}`,
    filmId: film.id,
    tmdbId: film.tmdb_id,
    type: mediaType,
    title: film.title,
    poster: resolvePosterUrl(film.poster_path),
    year: film.release_date ? new Date(film.release_date).getFullYear() : undefined,
    rating: film.kisisel_puan ?? undefined,
    watched: Boolean(film.izlendi),
    favorite: Boolean(film.is_favorite),
    watchlist: Boolean(film.is_watchlist),
    genres: Array.isArray(film.genres) ? film.genres : [],
    timestamp: parseUtcDate(film.izlenme_tarihi).getTime(),
    review: film.kisisel_yorum || undefined,
  };
}

export function useProfile({ userId }: UseProfileParams) {
  const [refreshKey, setRefreshKey] = useState(0);
  const { currentUser, token, updateUser } = useAuth();
  const [loading, setLoading] = useState(true);
  const [fetchedUser, setFetchedUser] = useState<any>(null);
  const [fetchedFilms, setFetchedFilms] = useState<any[]>([]);
  const [fetchedReviews, setFetchedReviews] = useState<any[]>([]);
  const [backendBadges, setBackendBadges] = useState<ProfileBadge[]>([]);
  const [backendGenres, setBackendGenres] = useState<string[]>([]);
  const [friendshipStatus, setFriendshipStatus] = useState<FriendshipStatus>({
    isFollowing: false,
    isFollower: false,
    isFriend: false,
    hasPendingSent: false,
    hasPendingReceived: false,
    pendingRequestId: null,
  });
  const [friendshipLoading, setFriendshipLoading] = useState(false);

  // String-safe comparison fixes "/profile/1" vs currentUser.id = 1 bug
  const profileUserId = userId ? String(userId) : currentUser?.id ? String(currentUser.id) : "";
  const isOwnProfile = Boolean(
    currentUser?.id && (!userId || String(userId) === String(currentUser.id))
  );

  const fetchFriendshipStatus = useCallback(async () => {
    if (!isOwnProfile && profileUserId && token) {
      try {
        setFriendshipLoading(true);
        const data = await socialService.getFriendshipStatus(profileUserId);
        setFriendshipStatus(data);
      } catch {
        // Ignore silently
      } finally {
        setFriendshipLoading(false);
      }
    }
  }, [profileUserId, isOwnProfile, token]);

  const fetchProfileData = useCallback(async () => {
    if (!profileUserId) {
      setLoading(false);
      return;
    }

    try {
      if (isOwnProfile) {
        const [meData, filmsData, reviewsData, statsData, genresData] =
          await Promise.all([
            userService.getUserProfile(),
            movieService.getUserMovies(),
            userService.getUserReviews(profileUserId),
            userService.getUserStats(),
            movieService.getGenreStats().catch(() => ({ genres: [] })),
          ]);

        setFetchedUser(meData);
        updateUser(normalizeAuthUser(meData));
        setFetchedFilms(Array.isArray(filmsData) ? filmsData : []);
        setFetchedReviews(Array.isArray(reviewsData) ? reviewsData : []);
        setBackendBadges(Array.isArray(statsData?.badges) ? statsData.badges : []);
        setBackendGenres(
          Array.isArray(genresData?.genres)
            ? genresData.genres.map((g: { name: string }) => g.name).slice(0, 5)
            : []
        );
      } else {
        const [userData, filmsData, reviewsData, statsData] = await Promise.all([
          userService.getUserProfile(profileUserId),
          userService.getUserFilms(profileUserId).catch(() => []),
          userService.getUserReviews(profileUserId).catch(() => []),
          userService.getUserStats(profileUserId).catch(() => ({ badges: [] })),
        ]);

        setFetchedUser(userData);
        setFetchedFilms(Array.isArray(filmsData) ? filmsData : []);
        setFetchedReviews(Array.isArray(reviewsData) ? reviewsData : []);
        setBackendBadges(Array.isArray(statsData?.badges) ? statsData.badges : []);

        // Derive favorite genres deterministically from fetched films
        const counts: Record<string, number> = {};
        for (const f of Array.isArray(filmsData) ? filmsData : []) {
          if (Array.isArray(f.genres)) {
            for (const g of f.genres) {
              counts[g] = (counts[g] || 0) + 1;
            }
          }
        }
        setBackendGenres(
          Object.entries(counts)
            .sort(([, a], [, b]) => b - a)
            .slice(0, 5)
            .map(([name]) => name)
        );
      }
    } catch {
      if (!isOwnProfile) setFetchedUser(null);
    } finally {
      setLoading(false);
    }
  }, [profileUserId, isOwnProfile, updateUser]);

  useEffect(() => {
    fetchProfileData();
    fetchFriendshipStatus();

    const onFocusRefresh = () => {
      if (document.visibilityState === "visible") {
        fetchProfileData();
        fetchFriendshipStatus();
      }
    };
    document.addEventListener("visibilitychange", onFocusRefresh);
    return () => document.removeEventListener("visibilitychange", onFocusRefresh);
  }, [fetchProfileData, fetchFriendshipStatus, refreshKey]);

  const profileUser = useMemo(() => {
    if (fetchedUser) {
      return normalizeAuthUser(fetchedUser);
    }
    if (isOwnProfile && currentUser) {
      return normalizeAuthUser(currentUser);
    }
    return null;
  }, [fetchedUser, isOwnProfile, currentUser]);

  const isFriend = !isOwnProfile && friendshipStatus.isFriend;
  const isFollowing = !isOwnProfile && friendshipStatus.isFollowing;

  const visibility = useMemo(() => {
    if (isOwnProfile) {
      return {
        canSeeWatched: true,
        canSeeFavorites: true,
        canSeeWatchlist: true,
        canSeeReviews: true,
      };
    }
    if (isFriend) {
      return {
        canSeeWatched: true,
        canSeeFavorites: true,
        canSeeWatchlist: false,
        canSeeReviews: true,
      };
    }
    return {
      canSeeWatched: true,
      canSeeFavorites: false,
      canSeeWatchlist: false,
      canSeeReviews: false,
    };
  }, [isOwnProfile, isFriend]);

  const library = useMemo<ProfileLibraryItem[]>(
    () => fetchedFilms.map(mapBackendFilmToItem),
    [fetchedFilms]
  );

  const watchedItems = useMemo(() => library.filter((i) => i.watched), [library]);
  const favoriteItems = useMemo(() => library.filter((i) => i.favorite), [library]);
  const watchlistItems = useMemo(() => library.filter((i) => i.watchlist), [library]);

  const reviewItems = useMemo<ProfileLibraryItem[]>(
    () =>
      fetchedReviews.map((review) => {
        const mediaType: "movie" | "series" | "anime" =
          review.media_type === "series" || review.media_type === "anime"
            ? review.media_type
            : "movie";
        const prefix =
          mediaType === "series" ? "tv" : mediaType === "anime" ? "anime" : "movie";
        return {
          id: `${prefix}-${review.tmdb_id}`,
          filmId: review.id,
          tmdbId: review.tmdb_id,
          type: mediaType,
          title: review.title,
          poster: resolvePosterUrl(review.poster_path),
          year: review.release_date ? new Date(review.release_date).getFullYear() : undefined,
          rating: review.kisisel_puan ?? undefined,
          watched: true,
          favorite: false,
          watchlist: false,
          genres: [],
          timestamp: parseUtcDate(review.izlenme_tarihi).getTime(),
          review: review.kisisel_yorum,
        };
      }),
    [fetchedReviews]
  );

  const stats = useMemo(
    () => ({
      totalMovies: watchedItems.filter((item) => item.type === "movie").length,
      totalSeries: watchedItems.filter((item) => item.type === "series").length,
      totalAnimes: watchedItems.filter((item) => item.type === "anime").length,
      totalFavorites: favoriteItems.length,
      totalWatchlist: watchlistItems.length,
      totalReviews: reviewItems.length,
    }),
    [watchedItems, favoriteItems, watchlistItems, reviewItems]
  );

  const availableTabs = useMemo<TabType[]>(() => {
    const tabs: TabType[] = [];
    if (visibility.canSeeWatched) tabs.push("watched");
    if (visibility.canSeeFavorites) tabs.push("favorites");
    if (visibility.canSeeWatchlist) tabs.push("watchlist");
    if (visibility.canSeeReviews) tabs.push("reviews");
    return tabs;
  }, [visibility]);

  const [activeTab, setActiveTab] = useState<TabType>(availableTabs[0] || "watched");

  useEffect(() => {
    if (!availableTabs.includes(activeTab)) {
      setActiveTab(availableTabs[0] || "watched");
    }
  }, [availableTabs, activeTab]);

  const handleFollow = useCallback(async () => {
    if (!profileUserId || !token) return;
    try {
      setFriendshipLoading(true);
      await socialService.sendFriendRequest(parseInt(profileUserId, 10));
      toast.success("Arkadaşlık isteği gönderildi");
      await fetchFriendshipStatus();
    } catch (error: any) {
      toast.error(error.response?.data?.detail || "İstek gönderilemedi");
    } finally {
      setFriendshipLoading(false);
    }
  }, [profileUserId, token, fetchFriendshipStatus]);

  const handleAcceptPending = useCallback(async () => {
    if (!friendshipStatus.pendingRequestId) return;
    try {
      setFriendshipLoading(true);
      await socialService.respondToFriendRequest(
        friendshipStatus.pendingRequestId,
        "accepted"
      );
      toast.success("Arkadaşlık isteği kabul edildi!");
      await Promise.all([fetchFriendshipStatus(), fetchProfileData()]);
    } catch (error: any) {
      toast.error(error.response?.data?.detail || "İstek kabul edilemedi");
    } finally {
      setFriendshipLoading(false);
    }
  }, [friendshipStatus.pendingRequestId, fetchFriendshipStatus, fetchProfileData]);

  const handleUnfollow = useCallback(async () => {
    if (!profileUserId || !token) return;
    try {
      setFriendshipLoading(true);
      await socialService.removeFriend(parseInt(profileUserId, 10));
      toast.success("Arkadaşlıktan çıkıldı");
      await Promise.all([fetchFriendshipStatus(), fetchProfileData()]);
    } catch (error: any) {
      toast.error(error.response?.data?.detail || "İşlem başarısız");
    } finally {
      setFriendshipLoading(false);
    }
  }, [profileUserId, token, fetchFriendshipStatus, fetchProfileData]);

  return {
    loading,
    profileUser,
    profileUserId,
    isOwnProfile,
    isFriend,
    isFollowing,
    friendshipStatus,
    friendshipLoading,
    handleFollow,
    handleAcceptPending,
    handleUnfollow,
    visibility,
    library,
    stats,
    activeTab,
    setActiveTab,
    availableTabs,
    watchedItems,
    favoriteItems,
    watchlistItems,
    reviewItems,
    calculatedBadges: backendBadges,
    favoriteGenres: backendGenres,
    refreshLibrary: () => setRefreshKey((prev) => prev + 1),
  };
}
