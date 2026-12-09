"use client"

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"

import { useHasPermission, useMyProfile, useMyQuota } from "@/features/profile/profile-hooks"
import { useSession } from "@/features/session/session-hooks"

import {
  createInstance,
  deleteInstance,
  fetchEveryonesInstances,
  fetchInstanceImages,
  fetchMyInstances,
  startInstance,
  stopInstance,
} from "./instance-api"
import { CHANGING_STATUSES, type Instance, type InstanceUsage } from "./instance-types"

const SECONDS_BETWEEN_REFRESHES_WHILE_CHANGING = 3

const instanceQueryKeys = {
  allLists: ["instances"] as const,
  myInstances: ["instances", "mine"] as const,
  everyonesInstances: ["instances", "everyone"] as const,
  images: ["instance-images"] as const,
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

export function useInstanceImages() {
  const session = useSession()
  return useQuery({
    queryKey: instanceQueryKeys.images,
    queryFn: fetchInstanceImages,
    enabled: session.status === "signed-in",
    staleTime: 5 * 60 * 1000,
  })
}

/** Adds up what my instances use, the same way the backend does: every instance that is not deleted counts. */
export function useMyInstanceUsage(): { usage: InstanceUsage | undefined; isPending: boolean } {
  const instances = useMyInstances()
  const quota = useMyQuota()
  if (!instances.data || !quota.data) {
    return { usage: undefined, isPending: instances.isPending || quota.isPending }
  }
  const countedInstances = instances.data.filter((instance) => instance.status !== "deleted")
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
