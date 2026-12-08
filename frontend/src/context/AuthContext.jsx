import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
} from 'react';
import {
  clearCsrfToken,
  registerUnauthorizedHandler,
  setCsrfToken,
} from '../services/apiClient';
import { authService } from '../services/authService';

export const AuthContext = createContext(null);

/**
 * Manages authenticated session state verified against the Flask backend.
 * Stores user profile strictly in React state and CSRF token in memory.
 */
export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [isCheckingAuth, setIsCheckingAuth] = useState(true);
  const [profilePhotoUrl, setProfilePhotoUrl] = useState('');
  const [photoRefreshKey, setPhotoRefreshKey] = useState(0);

  const verifySession = useCallback(async () => {
    setIsCheckingAuth(true);
    try {
      const response = await authService.getCurrentUser();
      const payload = response.data?.data;
      setUser(payload?.user ?? null);
      if (payload?.csrf_token) {
        setCsrfToken(payload.csrf_token);
      }
    } catch {
      setUser(null);
      clearCsrfToken();
    } finally {
      setIsCheckingAuth(false);
    }
  }, []);

  useEffect(() => {
    registerUnauthorizedHandler(() => {
      setUser(null);
    });
    verifySession();
    return () => registerUnauthorizedHandler(null);
  }, [verifySession]);

  useEffect(() => {
    let active = true;
    let currentBlobUrl = '';

    if (!user?.id || !user?.has_profile_photo) {
      setProfilePhotoUrl('');
      return undefined;
    }

    authService
      .getProfilePhoto()
      .then((response) => {
        if (!active) return;
        currentBlobUrl = URL.createObjectURL(response.data);
        setProfilePhotoUrl(currentBlobUrl);
      })
      .catch(() => {
        if (active) setProfilePhotoUrl('');
      });

    return () => {
      active = false;
      if (currentBlobUrl) {
        URL.revokeObjectURL(currentBlobUrl);
      }
    };
  }, [user?.id, user?.has_profile_photo, photoRefreshKey]);

  const register = useCallback(async (payload) => {
    const response = await authService.register(payload);
    return response.data;
  }, []);

  const login = useCallback(async (credentials) => {
    const response = await authService.login(credentials);
    const payload = response.data?.data;
    setUser(payload?.user ?? null);
    if (payload?.csrf_token) {
      setCsrfToken(payload.csrf_token);
    }
    setPhotoRefreshKey((k) => k + 1);
    return response.data;
  }, []);

  const logout = useCallback(async () => {
    try {
      await authService.logout();
    } finally {
      setUser(null);
      setProfilePhotoUrl('');
      clearCsrfToken();
    }
  }, []);

  const updateProfile = useCallback(async (payload) => {
    const response = await authService.updateProfile(payload);
    const updatedUser = response.data?.data?.user;
    if (updatedUser) {
      setUser(updatedUser);
    }
    return response.data;
  }, []);

  const uploadProfilePhoto = useCallback(async (file) => {
    const formData = new FormData();
    formData.append('photo', file);
    const response = await authService.uploadProfilePhoto(formData);
    const updatedUser = response.data?.data?.user;
    if (updatedUser) {
      setUser(updatedUser);
      setPhotoRefreshKey((k) => k + 1);
    }
    return response.data;
  }, []);

  const deleteProfilePhoto = useCallback(async () => {
    const response = await authService.deleteProfilePhoto();
    const updatedUser = response.data?.data?.user;
    if (updatedUser) {
      setUser(updatedUser);
      setProfilePhotoUrl('');
    }
    return response.data;
  }, []);

  return (
    <AuthContext.Provider
      value={{
        user,
        profilePhotoUrl,
        isAuthenticated: Boolean(user),
        isCheckingAuth,
        register,
        login,
        logout,
        updateProfile,
        uploadProfilePhoto,
        deleteProfilePhoto,
        verifySession,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
}
