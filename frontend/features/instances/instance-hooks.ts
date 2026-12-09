"use client"

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"

import { useHasPermission, useMyProfile, useMyQuota } from "@/features/profile/profile-hooks"
import { useSession } from "@/features/session/session-hooks"

import { ApiError } from "@/lib/api-client"

import {
  changeInstanceSshKeys,
  closeInstancePort,
  createInstance,
  deleteInstance,
  fetchEveryonesInstances,
  fetchInstance,
  fetchInstanceImages,
  fetchInstanceShares,
  fetchMyInstances,
  openInstancePort,
  shareInstance,
  startInstance,
  stopInstance,
  unshareInstance,
} from "./instance-api"
import { CHANGING_STATUSES, type Instance, type InstanceUsage } from "./instance-types"

const SECONDS_BETWEEN_REFRESHES_WHILE_CHANGING = 3

const MILLISECONDS_IN_A_DAY = 24 * 60 * 60 * 1000

/** Everything under "instances" is reloaded together: both lists and every single instance. */
const instanceQueryKeys = {
  allLists: ["instances"] as const,
  myInstances: ["instances", "mine"] as const,
  everyonesInstances: ["instances", "everyone"] as const,
  oneInstance: (instanceId: string) => ["instances", "one", instanceId] as const,
  images: ["instance-images"] as const,
  shares: (instanceId: string) => ["instance-shares", instanceId] as const,
}

function isChanging(instance: Instance): boolean {
  return CHANGING_STATUSES.includes(instance.status)
}

/** My instances. Refreshes by itself every few seconds while one of them is being created, started or stopped. */
export function useMyInstances() {
  const session = useSession()
  return useQuery({
    queryKey: instanceQueryKeys.myInstances,
    queryFn: fetchMyInstances,
    enabled: session.status === "signed-in",
    refetchInterval: (query) =>
      query.state.data?.some(isChanging) ? SECONDS_BETWEEN_REFRESHES_WHILE_CHANGING * 1000 : false,
  })
}

/** Everyone's instances, for people with instances.view_all. Only loads while `isWanted` is true. */
export function useEveryonesInstances(isWanted: boolean) {
  const session = useSession()
  const canViewAllInstances = useHasPermission("instances.view_all")
  return useQuery({
    queryKey: instanceQueryKeys.everyonesInstances,
    queryFn: fetchEveryonesInstances,
    enabled: session.status === "signed-in" && canViewAllInstances && isWanted,
    refetchInterval: (query) =>
      query.state.data?.some(isChanging) ? SECONDS_BETWEEN_REFRESHES_WHILE_CHANGING * 1000 : false,
  })
}

/** One instance, for its own page. Refreshes by itself while it is being created, started, stopped or deleted. */
export function useInstance(instanceId: string) {
  const session = useSession()
  return useQuery({
    queryKey: instanceQueryKeys.oneInstance(instanceId),
    queryFn: () => fetchInstance(instanceId),
    enabled: session.status === "signed-in",
    // Not found (deleted, or not mine to see) will not change by asking again.
    retry: (failureCount, error) => !(error instanceof ApiError && error.status === 404) && failureCount < 3,
    refetchInterval: (query) =>
      query.state.data && isChanging(query.state.data) ? SECONDS_BETWEEN_REFRESHES_WHILE_CHANGING * 1000 : false,
  })
}

/** The instance does not exist any more (deleted), or I may not see it (for example after leaving a share). */
export function isInstanceNotFound(error: Error | null): boolean {
  return error instanceof ApiError && error.status === 404
}

/** Reloads every instance list and page, for example after an SSH key was deleted in Settings. */
export function useReloadInstances() {
  const queryClient = useQueryClient()
  return () => queryClient.invalidateQueries({ queryKey: instanceQueryKeys.allLists })
}

function hasExpired(instance: Instance): boolean {
  return instance.expires_at !== null && new Date(instance.expires_at).getTime() <= Date.now()
}

/** "Never", "Expired", or "in 12 days". */
export function describeExpiry(expiresAt: string | null): string {
  if (expiresAt === null) {
    return "Never"
  }
  const daysLeft = Math.ceil((new Date(expiresAt).getTime() - Date.now()) / MILLISECONDS_IN_A_DAY)
  if (daysLeft <= 0) {
    return "Expired"
  }
  return new Intl.RelativeTimeFormat(undefined, { numeric: "auto" }).format(daysLeft, "day")
}

/** What I may do with an instance, by the same rules as the backend. Used by the list and the instance page. */
export function useInstancePermissions(instance: Instance) {
  const { data: myProfile } = useMyProfile()
  const canManageAllInstances = useHasPermission("instances.manage_all")
  // The backend allows changing an instance to its owner, or to anyone with instances.manage_all.
  const mayChange = instance.owner_user_id === myProfile?.id || canManageAllInstances
  const isGoingAway = instance.status === "deleting" || instance.status === "deleted"
  return {
    mayChange,
    // Only a stopped instance can be started, and not once it expired: it is deleted after the grace period.
    // A failed one is deleted instead.
    canStart: mayChange && !hasExpired(instance) && instance.status === "stopped",
    canStop: mayChange && instance.status === "running",
    canDelete: mayChange && !isGoingAway,
    canShare: mayChange && !isGoingAway,
    canChangeSshKeys: mayChange && !isGoingAway,
    /** Ports can only be opened on a Mac where instances have their own address. */
    canChangePorts: mayChange && !isGoingAway && instance.instance_network === "bridged",
    /** Shared with me, and not mine to change: I can only leave it. */
    canOnlyLeave: instance.is_shared_with_me && !mayChange,
  }
}

export function useInstanceImages() {
  const session = useSession()
  return useQuery({
    queryKey: instanceQueryKeys.images,
    queryFn: fetchInstanceImages,
    enabled: session.status === "signed-in",
    staleTime: 5 * 60 * 1000,
  })
}

/** Adds up what my instances use, the same way the backend does: every instance I own that is not deleted
 * counts. Instances shared with me count against their owner, not me. */
export function useMyInstanceUsage(): { usage: InstanceUsage | undefined; isPending: boolean } {
  const instances = useMyInstances()
  const quota = useMyQuota()
  if (!instances.data || !quota.data) {
    return { usage: undefined, isPending: instances.isPending || quota.isPending }
  }
  const countedInstances = instances.data.filter(
    (instance) => instance.status !== "deleted" && !instance.is_shared_with_me
  )
  const sum = (pick: (instance: Instance) => number) =>
    countedInstances.reduce((total, instance) => total + pick(instance), 0)
  return {
    isPending: false,
    usage: {
      used: {
        instances: countedInstances.length,
        cpu_cores: sum((instance) => instance.cpu_cores),
        memory_in_gigabytes: sum((instance) => instance.memory_in_gigabytes),
        disk_in_gigabytes: sum((instance) => instance.disk_in_gigabytes),
      },
      maximum: {
        instances: quota.data.effective.maximum_instances,
        cpu_cores: quota.data.effective.maximum_cpu_cores,
        memory_in_gigabytes: quota.data.effective.maximum_memory_in_gigabytes,
        disk_in_gigabytes: quota.data.effective.maximum_disk_in_gigabytes,
      },
    },
  }
}

/**
 * Every action answers with the updated instance: show it in the lists straight away, then reload them.
 * A new instance of mine is added to my list; an admin acting on someone else's only updates the lists it is in.
 */
function useShowUpdatedInstance() {
  const queryClient = useQueryClient()
  const { data: myProfile } = useMyProfile()
  return (updatedInstance: Instance) => {
    const replaceIn = (currentInstances: Instance[]) =>
      currentInstances.map((instance) => (instance.id === updatedInstance.id ? updatedInstance : instance))

    queryClient.setQueryData<Instance[]>(instanceQueryKeys.myInstances, (currentInstances = []) => {
      const isInList = currentInstances.some((instance) => instance.id === updatedInstance.id)
      if (isInList) {
        return replaceIn(currentInstances)
      }
      return updatedInstance.owner_user_id === myProfile?.id ? [updatedInstance, ...currentInstances] : currentInstances
    })
    queryClient.setQueryData<Instance[]>(instanceQueryKeys.everyonesInstances, (currentInstances) =>
      currentInstances ? replaceIn(currentInstances) : currentInstances
    )
    queryClient.setQueryData<Instance>(instanceQueryKeys.oneInstance(updatedInstance.id), updatedInstance)
    return queryClient.invalidateQueries({ queryKey: instanceQueryKeys.allLists })
  }
}

export function useCreateInstance() {
  return useMutation({ mutationFn: createInstance, onSuccess: useShowUpdatedInstance() })
}

export function useStartInstance() {
  return useMutation({ mutationFn: startInstance, onSuccess: useShowUpdatedInstance() })
}

export function useStopInstance() {
  return useMutation({ mutationFn: stopInstance, onSuccess: useShowUpdatedInstance() })
}

export function useDeleteInstance() {
  return useMutation({ mutationFn: deleteInstance, onSuccess: useShowUpdatedInstance() })
}

export function useChangeInstanceSshKeys() {
  return useMutation({ mutationFn: changeInstanceSshKeys, onSuccess: useShowUpdatedInstance() })
}

export function useOpenInstancePort() {
  return useMutation({ mutationFn: openInstancePort, onSuccess: useShowUpdatedInstance() })
}

export function useCloseInstancePort() {
  return useMutation({ mutationFn: closeInstancePort, onSuccess: useShowUpdatedInstance() })
}

/** Who an instance is shared with. Only loads while it is wanted (the share dialog is open, or its page). */
export function useInstanceShares(instanceId: string, isWanted: boolean) {
  return useQuery({
    queryKey: instanceQueryKeys.shares(instanceId),
    queryFn: () => fetchInstanceShares(instanceId),
    enabled: isWanted,
  })
}

/** After sharing or unsharing: reload who has access, and the lists (they show how many people). */
function useReloadAfterSharing() {
  const queryClient = useQueryClient()
  return (instanceId: string) =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: instanceQueryKeys.shares(instanceId) }),
      queryClient.invalidateQueries({ queryKey: instanceQueryKeys.allLists }),
    ])
}

export function useShareInstance() {
  const reloadAfterSharing = useReloadAfterSharing()
  return useMutation({
    mutationFn: shareInstance,
    onSuccess: (_share, { instanceId }) => reloadAfterSharing(instanceId),
  })
}

export function useUnshareInstance() {
  const reloadAfterSharing = useReloadAfterSharing()
  return useMutation({
    mutationFn: unshareInstance,
    onSuccess: (_nothing, { instanceId }) => reloadAfterSharing(instanceId),
  })
}
