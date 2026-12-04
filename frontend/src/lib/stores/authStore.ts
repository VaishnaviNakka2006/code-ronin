import { writable } from 'svelte/store';

import { supabase } from '$lib/supabaseClient';
import type { User, Session } from '@supabase/supabase-js';

export const user = writable<User | null>(null);
export const session = writable<Session | null>(null);

export const signInWithGoogle = async () => {
  try {
    const { data, error } =
      await supabase.auth.signInWithOAuth({
        provider: 'google',
        options: {
          redirectTo: `${window.location.origin}/auth/callback`
        }
      });

    if (error) {
      console.error('Google login error:', error);
    }

    return data;
  } catch (err) {
    console.error('Google login error:', err);
  }
};

export const signInWithDiscord = async () => {
  try {
    const { data, error } =
      await supabase.auth.signInWithOAuth({
        provider: 'discord',
        options: {
          redirectTo: `${window.location.origin}/auth/callback`
        }
      });

    if (error) {
      console.error('Discord login error:', error);
    }

    return data;
  } catch (err) {
    console.error('Discord login error:', err);
  }
};

export const signInWithApple = async () => {
  try {
    const { data, error } =
      await supabase.auth.signInWithOAuth({
        provider: 'apple',
        options: {
          redirectTo: `${window.location.origin}/auth/callback`
        }
      });

    if (error) {
      console.error('Apple login error:', error);
    }

    return data;
  } catch (err) {
    console.error('Apple login error:', err);
  }
};

export const signOut = async () => {
  try {
    const { error } = await supabase.auth.signOut();

    if (error) {
      console.error('Sign out error:', error);
    }
  } catch (err) {
    console.error('Sign out error:', err);
  }

  window.location.href = '/login';
};

supabase.auth.onAuthStateChange(async (event, sess) => {
  console.log('Auth event:', event);

  try {
    session.set(sess);
    user.set(sess?.user ?? null);

    if (!sess?.user) {
      return;
    }

    console.log('Logged in user:', sess.user);

    const userId = sess.user.id;

    const { data: existingProfile, error: profileError } =
      await supabase
        .from('profiles')
        .select('*')
        .eq('id', userId)
        .maybeSingle();

    console.log('PROFILE CHECK:', existingProfile);
    console.log('PROFILE CHECK ERROR:', profileError);

    if (profileError) {
      console.error('PROFILE QUERY FAILED:', profileError);
      return;
    }

    if (!existingProfile) {
      console.log('NO PROFILE FOUND');

      const emailName =
        sess.user.email?.split('@')[0] || 'Player';

      const username =
        `${emailName}_${Math.floor(
          Math.random() * 10000
        )}`;

      console.log('TRYING TO INSERT PROFILE');

      console.log({
        id: userId,
        username,
        xp: 0,
        rank: 'Scavenger',
        streak_days: 0
      });

      const result =
        await supabase
          .from('profiles')
          .insert({
            id: userId,
            username,
            xp: 0,
            rank: 'Scavenger',
            streak_days: 0
          })
          .select();

      console.log('INSERT RESULT:', result);

    } else {
      console.log(
        'Profile already exists'
      );
    }
  } catch (err) {
    // Silently fail — Supabase may be unreachable (DNS/network issue)
    console.error('Auth state change handler error:', err);
  }
});

supabase.auth.getSession().then(({ data }) => {
  try {
    session.set(data.session);
    user.set(data.session?.user ?? null);

    console.log(
      'Current session:',
      data.session
    );
  } catch (err) {
    // Silently fail — Supabase may be unreachable
    console.error('getSession error:', err);
  }
});