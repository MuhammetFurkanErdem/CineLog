import axios from "axios";
import { config } from "../config";

const API_BASE_URL = config.apiBaseUrl;

const api = axios.create({
  baseURL: API_BASE_URL,
});

// Her istekte token'ı header'a ekle
api.interceptors.request.use((reqConfig) => {
  const token = localStorage.getItem("access_token");
  if (token) {
    reqConfig.headers.Authorization = `Bearer ${token}`;
  }
  return reqConfig;
});

// 401 hatası gelirse (login/register istekleri hariç) oturumu temizle ve /login'e yönlendir
api.interceptors.response.use(
  (response) => response,
  (error) => {
    const requestUrl: string = error.config?.url || "";
    const isAuthSubmit =
      requestUrl.includes("/auth/login") ||
      requestUrl.includes("/auth/register") ||
      requestUrl.includes("/auth/google");

    if (error.response?.status === 401 && !isAuthSubmit) {
      localStorage.removeItem("access_token");
      localStorage.removeItem("currentUser");
      window.dispatchEvent(new Event("cinelog-auth-change"));
      if (window.location.pathname !== "/login" && window.location.pathname !== "/reset-password") {
        window.location.href = "/login";
      }
    }
    return Promise.reject(error);
  }
);

// ============================================================================
// SHARED HELPERS
// ============================================================================
export const PLACEHOLDER_POSTER = "/placeholder-movie.svg";
export const DEFAULT_AVATAR = "/default-avatar.svg";

export function resolvePosterUrl(posterPath?: string | null): string {
  if (!posterPath) return PLACEHOLDER_POSTER;
  if (posterPath.startsWith("http://") || posterPath.startsWith("https://")) {
    return posterPath;
  }
  if (posterPath.startsWith("/")) {
    if (posterPath.endsWith(".svg")) return posterPath;
    return `https://image.tmdb.org/t/p/w500${posterPath}`;
  }
  return PLACEHOLDER_POSTER;
}

export function stripHtml(html?: string | null): string {
  if (!html) return "";
  return html.replace(/<[^>]*>/g, " ").replace(/\s+/g, " ").trim();
}

export function parseUtcDate(value?: string | null): Date {
  if (!value) return new Date();
  const hasTimezone = /[zZ]$|[+-]\d{2}:?\d{2}$/.test(value);
  return new Date(hasTimezone ? value : `${value}Z`);
}

// ============================================================================
// UNIFIED MEDIA INTERFACE
// ============================================================================
export interface UnifiedMedia {
  id: number | string;
  title: string;
  posterUrl: string;
  year: string;
  rating: number;
  type: "movie" | "series" | "anime";
  overview?: string;
  genres?: string[];
  status?: string;
  episodes?: number;
}

export const authService = {
  getCurrentUser: async () => {
    const response = await api.get("/auth/me");
    return response.data;
  },

  refreshToken: async () => {
    const response = await api.post("/auth/refresh");
    return response.data;
  },

  logout: () => {
    localStorage.removeItem("access_token");
    localStorage.removeItem("currentUser");
    window.dispatchEvent(new Event("cinelog-auth-change"));
    window.location.href = "/login";
  },

  forgotPassword: async (email: string) => {
    const response = await api.post("/auth/forgot-password", { email });
    return response.data;
  },

  resetPassword: async (token: string, new_password: string) => {
    const response = await api.post("/auth/reset-password", { token, new_password });
    return response.data;
  },
};

export const userService = {
  getUserProfile: async (userId?: string) => {
    const url = userId ? `/users/${userId}` : "/users/me";
    const response = await api.get(url);
    return response.data;
  },

  updateProfile: async (userData: {
    username?: string;
    display_name?: string;
    bio?: string;
    picture?: string;
  }) => {
    const response = await api.put("/users/me", userData);
    return response.data;
  },

  getUserStats: async (userId?: string) => {
    const url = userId ? `/users/${userId}/stats` : "/users/me/stats";
    const response = await api.get(url);
    return response.data;
  },

  getUserFilms: async (userId: string) => {
    const response = await api.get(`/users/${userId}/films`);
    return response.data;
  },

  getUserReviews: async (userId: string) => {
    const response = await api.get(`/users/${userId}/reviews`);
    return response.data;
  },
};

export const movieService = {
  searchMovies: async (query: string, page: number = 1) => {
    const response = await api.get("/movies/search", { params: { query, page } });
    return response.data;
  },

  getPopularMovies: async (page: number = 1) => {
    const response = await api.get("/movies/popular", { params: { page } });
    return response.data;
  },

  getTrendingMovies: async () => {
    const response = await api.get("/movies/trending");
    return response.data;
  },

  getMovieDetails: async (tmdbId: number) => {
    const response = await api.get(`/movies/tmdb/${tmdbId}`);
    return response.data;
  },

  getSimilarMovies: async (tmdbId: number, limit: number = 10) => {
    const response = await api.get(`/movies/tmdb/${tmdbId}/similar`, { params: { limit } });
    return response.data;
  },

  getUserMovies: async (mediaType?: "movie" | "series" | "anime") => {
    const response = await api.get("/movies/my-list", {
      params: mediaType ? { media_type: mediaType } : undefined,
    });
    return response.data;
  },

  addMovie: async (movieData: Record<string, unknown>) => {
    const response = await api.post("/movies/add", movieData);
    return response.data;
  },

  updateMovie: async (filmId: number, updateData: Record<string, unknown>) => {
    const response = await api.put(`/movies/${filmId}`, updateData);
    return response.data;
  },

  deleteMovie: async (filmId: number) => {
    const response = await api.delete(`/movies/${filmId}`);
    return response.data;
  },

  getMovieReviews: async (
    tmdbId: number,
    mediaType: "movie" | "series" | "anime" = "movie"
  ) => {
    const response = await api.get(`/movies/tmdb/${tmdbId}/reviews`, {
      params: { media_type: mediaType },
    });
    return response.data;
  },

  getGenreStats: async () => {
    const response = await api.get("/movies/my-genres");
    return response.data;
  },
};

export const socialService = {
  getFeed: async (
    limit: number = 20,
    source: "all" | "friends" | "me" = "all",
    offset: number = 0
  ) => {
    const response = await api.get("/social/feed", { params: { limit, source, offset } });
    return response.data;
  },

  getFriends: async () => {
    const response = await api.get("/social/friends");
    return response.data;
  },

  getFriendshipStatus: async (targetUserId: string | number) => {
    const response = await api.get(`/social/friends/status/${targetUserId}`);
    return response.data;
  },

  searchUsers: async (username: string) => {
    const response = await api.get(`/users/search/${encodeURIComponent(username)}`);
    return response.data;
  },

  sendFriendRequest: async (friendId: number) => {
    const response = await api.post("/social/friends/request", { friend_id: friendId });
    return response.data;
  },

  getFriendRequests: async () => {
    const response = await api.get("/social/friends/requests");
    return response.data;
  },

  respondToFriendRequest: async (
    friendshipId: number,
    status: "accepted" | "rejected"
  ) => {
    const response = await api.put(`/social/friends/requests/${friendshipId}`, { status });
    return response.data;
  },

  removeFriend: async (friendId: number) => {
    const response = await api.delete(`/social/friends/${friendId}`);
    return response.data;
  },

  getCompatibility: async (friendId: number) => {
    const response = await api.get(`/social/compatibility/${friendId}`);
    return response.data;
  },

  getWeeklyMovieCount: async () => {
    const response = await api.get("/movies/my-list");
    const items = response.data || [];

    const oneWeekAgo = new Date();
    oneWeekAgo.setDate(oneWeekAgo.getDate() - 7);

    const weeklyItems = items.filter((item: { izlendi?: boolean; izlenme_tarihi?: string }) => {
      if (!item.izlendi || !item.izlenme_tarihi) return false;
      return parseUtcDate(item.izlenme_tarihi) >= oneWeekAgo;
    });

    return weeklyItems.length;
  },

  likeActivity: async (filmId: number) => {
    const response = await api.post(`/social/activity/${filmId}/like`);
    return response.data;
  },

  unlikeActivity: async (filmId: number) => {
    const response = await api.delete(`/social/activity/${filmId}/like`);
    return response.data;
  },

  getActivityInteractions: async (filmId: number) => {
    const response = await api.get(`/social/activity/${filmId}/interactions`);
    return response.data;
  },

  addComment: async (filmId: number, content: string) => {
    const response = await api.post(`/social/activity/${filmId}/comment`, {
      film_id: filmId,
      content,
    });
    return response.data;
  },

  deleteComment: async (commentId: number) => {
    const response = await api.delete(`/social/activity/comment/${commentId}`);
    return response.data;
  },

  updateComment: async (commentId: number, content: string) => {
    const response = await api.put(`/social/activity/comment/${commentId}`, { content });
    return response.data;
  },
};

export const aiService = {
  getMovieRecommendations: async (movieId: number, limit: number = 10) => {
    const response = await api.get(`/ai/recommendations/${movieId}`, { params: { limit } });
    return response.data;
  },

  getPersonalizedRecommendations: async (limit: number = 12) => {
    const response = await api.get("/ai/recommendations/user/personalized", {
      params: { limit },
    });
    return response.data;
  },

  retrainModel: async () => {
    const response = await api.post("/ai/retrain");
    return response.data;
  },
};

export const externalService = {
  getPopularTVShows: async (limit: number = 24) => {
    const response = await api.get("/external/tv/popular", { params: { limit } });
    return response.data;
  },

  searchTVShows: async (query: string) => {
    const response = await api.get("/external/tv/search", { params: { query } });
    return response.data;
  },

  getTVShowDetails: async (showId: number) => {
    const response = await api.get(`/external/tv/${showId}`);
    return response.data;
  },

  getTopAnime: async (limit: number = 25) => {
    const response = await api.get("/external/anime/top", {
      params: { limit, filter_type: "bypopularity" },
    });
    return response.data;
  },

  searchAnime: async (query: string, limit: number = 25) => {
    const response = await api.get("/external/anime/search", { params: { query, limit } });
    return response.data;
  },

  getAnimeFullDetails: async (animeId: number) => {
    const response = await api.get(`/external/anime/${animeId}/full`);
    return response.data;
  },

  getEnrichedTVData: async (title: string) => {
    try {
      const searchResponse = await api.get("/external/tv/search", {
        params: { query: title },
      });
      if (!searchResponse.data || searchResponse.data.length === 0) return null;
      const firstResult = searchResponse.data[0];
      const showId = firstResult.show?.id || firstResult.id;
      if (!showId) return null;
      const detailsResponse = await api.get(`/external/tv/${showId}`);
      return detailsResponse.data;
    } catch {
      return null;
    }
  },
};

// ============================================================================
// ANIME PROXY WRAPPER (Backend Jikan + AniList fallback — zero browser timeout)
// ============================================================================
export const jikanService = {
  searchAnime: async (query: string = "") => {
    const trimmed = query.trim();
    if (!trimmed) {
      return externalService.getTopAnime(25);
    }
    return externalService.searchAnime(trimmed, 25);
  },

  getAnimeFullDetails: async (animeId: number) => {
    return externalService.getAnimeFullDetails(animeId);
  },

  getEnrichedAnimeData: async (title: string) => {
    try {
      const searchResults = await jikanService.searchAnime(title);
      if (!searchResults || searchResults.length === 0) return null;
      const firstResult = searchResults[0];
      const fullDetails = await jikanService.getAnimeFullDetails(firstResult.mal_id);
      return {
        ...fullDetails.info,
        characters: fullDetails.characters,
        staff: fullDetails.staff,
      };
    } catch {
      return null;
    }
  },
};

// ============================================================================
// UNIFIED SEARCH API
// ============================================================================
export const unifiedSearchAPI = {
  searchMovies: async (query: string, page: number = 1): Promise<UnifiedMedia[]> => {
    const endpoint = query.trim() ? "/movies/search" : "/movies/popular";
    const params = query.trim() ? { query: query.trim(), page } : { page };
    const response = await api.get(endpoint, { params });
    const movies = response.data || [];

    return movies.map((movie: any) => ({
      id: movie.id,
      title: movie.title || movie.original_title || "Unknown Title",
      posterUrl: resolvePosterUrl(movie.poster_path),
      year: movie.release_date
        ? new Date(movie.release_date).getFullYear().toString()
        : "N/A",
      rating: movie.vote_average ? parseFloat(movie.vote_average.toFixed(1)) : 0,
      type: "movie" as const,
      overview: movie.overview || "",
      genres: movie.genres?.map((g: any) => g.name) || [],
    }));
  },

  searchSeries: async (query: string): Promise<UnifiedMedia[]> => {
    const trimmed = query.trim();
    const shows = trimmed
      ? await externalService.searchTVShows(trimmed)
      : await externalService.getPopularTVShows(24);

    return (shows || []).map((item: any) => {
      const show = item.show || item;
      return {
        id: `tv-${show.id}`,
        title: show.name || "Unknown Show",
        posterUrl: show.image?.medium || show.image?.original || PLACEHOLDER_POSTER,
        year: show.premiered
          ? new Date(show.premiered).getFullYear().toString()
          : "N/A",
        rating: show.rating?.average ? parseFloat(show.rating.average.toFixed(1)) : 0,
        type: "series" as const,
        overview: stripHtml(show.summary),
        genres: show.genres || [],
        status: show.status || "",
      };
    });
  },

  searchAnime: async (query: string): Promise<UnifiedMedia[]> => {
    const animeList = await jikanService.searchAnime(query);

    return (animeList || []).map((anime: any) => ({
      id: `anime-${anime.mal_id}`,
      title: anime.title || anime.title_english || "Unknown Anime",
      posterUrl:
        anime.images?.jpg?.large_image_url ||
        anime.images?.jpg?.image_url ||
        PLACEHOLDER_POSTER,
      year: anime.year?.toString() || anime.aired?.string?.slice(0, 4) || "N/A",
      rating: anime.score ? parseFloat(Number(anime.score).toFixed(1)) : 0,
      type: "anime" as const,
      overview: anime.synopsis || "",
      genres: anime.genres?.map((g: any) => g.name) || [],
      status: anime.status || "",
      episodes: anime.episodes || 0,
    }));
  },
};

export default api;
