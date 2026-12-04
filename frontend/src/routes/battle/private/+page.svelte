<script lang="ts">
  import { onMount } from 'svelte';
  import { goto } from '$app/navigation';
  import { battleWS } from '$lib/services/battleWebSocket';
  import { supabase } from '$lib/supabaseClient';

  // Mode: 'host' | 'join'
  let mode: 'host' | 'join' = 'host';
  let difficulty = 'easy';
  let pin = '';
  let statusText = '';
  let errorText = '';
  let isCreating = false;
  let isJoining = false;
  let createdPin = '';
  let createdRoomId = '';

  let unsubscribeStatus: (() => void) | null = null;
  let unsubscribeMessage: (() => void) | null = null;

  function updateStatus(status: string) {
    switch (status) {
      case 'disconnected':
        statusText = 'Disconnected. Reconnecting...';
        break;
      case 'connecting':
        statusText = 'Connecting...';
        break;
      case 'connected':
        if (mode === 'host') {
          statusText = 'Ready. Select difficulty and create room.';
        } else {
          statusText = 'Ready. Enter PIN to join.';
        }
        break;
      case 'in_queue':
        statusText = `Searching (${difficulty})...`;
        break;
      case 'matched':
        statusText = 'Match found! Redirecting...';
        break;
      default:
        statusText = '';
    }
  }

  async function createPrivateRoom() {
    isCreating = true;
    errorText = '';
    try {
      await battleWS.connect();
      battleWS.createPrivateRoom(difficulty);
    } catch (err) {
      console.error('Create private room failed:', err);
      errorText = 'Failed to create private room.';
      isCreating = false;
    }
  }

  async function joinPrivateRoom() {
    if (!pin.trim() || pin.length !== 6) {
      errorText = 'Please enter a valid 6-character PIN.';
      return;
    }
    isJoining = true;
    errorText = '';
    try {
      await battleWS.connect();
      battleWS.joinPrivateRoom(pin.trim());
    } catch (err) {
      console.error('Join private room failed:', err);
      errorText = 'Failed to join private room.';
      isJoining = false;
    }
  }

  function copyPin() {
    if (createdPin) {
      navigator.clipboard.writeText(createdPin);
      statusText = 'PIN copied to clipboard!';
      setTimeout(() => {
        if (statusText === 'PIN copied to clipboard!') {
          statusText = 'Share this PIN with your friend to join.';
        }
      }, 2000);
    }
  }

  onMount(() => {
    async function setup() {
      try {
        await battleWS.connect();

        unsubscribeStatus = battleWS.status.subscribe((status) => {
          console.log('Private battle status:', status);
          updateStatus(status);
          isCreating = false;
          isJoining = false;
        });

        unsubscribeMessage = battleWS.onMessage((event) => {
          console.log('PRIVATE BATTLE EVENT:', event);

          if (event.type === 'private_room_created') {
            console.log('Private room created:', event);
            createdPin = event.pin;
            createdRoomId = event.room_id;
            statusText = `Room created! PIN: ${event.pin} — Share with your friend.`;
            errorText = '';
          }

          if (event.type === 'battle_found') {
            console.log('MATCH FOUND:', event);
            goto(`/battle/${event.room_id}`);
          }

          if (event.type === 'error') {
            console.error('Private battle error:', event.message);
            errorText = event.message || 'Battle error.';
            statusText = '';
            isCreating = false;
            isJoining = false;
          }

          if (event.type === 'room_joined') {
            console.log('Joined room:', event.room_id);
          }
        });
      } catch (err) {
        console.error('Private battle WebSocket connection failed:', err);
        errorText = 'Failed to connect to battle server.';
      }
    }

    setup();

    return () => {
      if (unsubscribeStatus) {
        unsubscribeStatus();
      }
      if (unsubscribeMessage) {
        unsubscribeMessage();
      }
    };
  });
</script>

<div class="min-h-screen bg-neon-dark p-8">
  <div class="max-w-md mx-auto">

    <h1 class="text-3xl font-mono glow-text mb-6">
      🔐 Private Battle
    </h1>

    <!-- Mode Tabs -->
    <div class="mb-6 border-b border-neon-cyan/30">
      <div class="flex">
        <button
          on:click={() => { mode = 'host'; errorText = ''; statusText = ''; }}
          class={`flex-1 py-3 px-4 font-mono text-sm transition ${
            mode === 'host'
              ? 'bg-neon-cyan/20 text-neon-cyan border-b-2 border-neon-cyan'
              : 'text-gray-500 hover:text-neon-cyan'
          }`}
        >
          CREATE ROOM
        </button>
        <button
          on:click={() => { mode = 'join'; errorText = ''; statusText = ''; }}
          class={`flex-1 py-3 px-4 font-mono text-sm transition ${
            mode === 'join'
              ? 'bg-neon-cyan/20 text-neon-cyan border-b-2 border-neon-cyan'
              : 'text-gray-500 hover:text-neon-cyan'
          }`}
        >
          JOIN ROOM
        </button>
      </div>
    </div>

    <div class="bg-black/40 p-6 rounded-lg border border-neon-cyan">

      <!-- HOST MODE -->
      {#if mode === 'host'}
        <div class="space-y-6">

          <div>
            <label class="block mb-2 text-sm text-neon-cyan">
              Difficulty
            </label>
            <select
              bind:value={difficulty}
              disabled={isCreating}
              class="w-full bg-black/60 border border-neon-cyan rounded p-2"
            >
              <option value="easy">Easy</option>
              <option value="medium">Medium</option>
              <option value="hard">Hard</option>
            </select>
          </div>

          <button
            on:click={createPrivateRoom}
            disabled={isCreating}
            class="w-full px-4 py-3 rounded bg-neon-cyan text-black font-bold hover:shadow-[0_0_20px_#00f3ff] transition disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {isCreating ? 'CREATING...' : 'CREATE PRIVATE ROOM'}
          </button>

          {#if createdPin}
            <div class="space-y-3 p-4 bg-black/60 border border-neon-cyan/50 rounded-lg animate-pulse">
              <p class="text-sm text-gray-400">Share this PIN with your friend:</p>
              <div class="flex gap-3">
                <span class="flex-1 font-mono text-3xl text-neon-cyan tracking-widest text-center bg-black/40 rounded p-4 border border-neon-cyan/30">
                  {createdPin}
                </span>
                <button
                  on:click={copyPin}
                  class="px-4 py-2 bg-neon-cyan/20 border border-neon-cyan text-neon-cyan rounded-lg hover:bg-neon-cyan/30 transition-all font-mono"
                >
                  COPY
                </button>
              </div>
              <p class="text-xs text-gray-500 text-center">
                PIN expires in 10 minutes if unused
              </p>
            </div>
          {/if}

          <div class="text-sm font-mono text-neon-cyan min-h-[2rem]">
            {statusText}
          </div>

        </div>

      <!-- JOIN MODE -->
      {:else}
        <div class="space-y-6">

          <div>
            <label class="block mb-2 text-sm text-neon-cyan">
              Enter PIN
            </label>
            <input
              bind:value={pin}
              maxlength={6}
              placeholder="A7K9M2"
              class="w-full bg-black/60 border border-neon-cyan rounded p-3 text-center text-2xl font-mono tracking-widest uppercase"
              on:keydown={(e) => { if (e.key === 'Enter') joinPrivateRoom(); }}
            />
          </div>

          <button
            on:click={joinPrivateRoom}
            disabled={isJoining || !pin.trim() || pin.length !== 6}
            class="w-full px-4 py-3 rounded bg-neon-magenta text-black font-bold hover:shadow-[0_0_20px_#f000ff] transition disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {isJoining ? 'JOINING...' : 'JOIN BATTLE'}
          </button>

          <div class="text-sm font-mono text-neon-cyan min-h-[2rem]">
            {statusText}
          </div>

        </div>
      {/if}

      {#if errorText}
        <div class="mt-4 p-3 bg-red-500/20 border border-red-500/50 rounded-lg text-red-400 text-sm font-mono">
          {errorText}
        </div>
      {/if}

    </div>

    <a
      href="/battle/lobby"
      class="block mt-6 text-center text-sm text-gray-400 hover:text-neon-cyan transition"
    >
      ← Back to Public Matchmaking
    </a>

  </div>
</div>