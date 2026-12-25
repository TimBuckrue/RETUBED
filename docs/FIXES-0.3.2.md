# Fixes in RETUBED 0.3.2

For game build v200609 ("Update 3 - Meatmas").

Every method of the rebuilt game was compared with the Quest version's machine code. This page lists all 206 repairs that came out of it. Each line names the game class and what now matches the Quest version. The evidence for each one is in [REPAIRS.md](../port/REPAIRS.md), rows 600 to 863.

Most of these change nothing a player can see. The ones a player can notice are in the [changelog](CHANGELOG.md).

## Guns and held items

- MagazinePalming.Update: the other palming's active index is read before StopMagPalming
- DetachablePlug.PluggedIn: one rotate tween, whose onComplete gets the plug-in callback
- ActionLock.Update: the call of UpdateCyclic dereferences the bolt again
- BreachLoadingFirearm.Update: the hammer cock ranges read the break action hinge and the falling block before the equal-range test
- CHIP.RestoreState: the saved state is cast to CHIP.SavedState before StoredItems is cleared
- Barrel.OnMuzzleAttachmentAdded / OnMuzzleAttachmentRemoved: the combined and removed sub-mount handlers are cast before they are stored
- BreakActionHingePhysical.Init: the barrel body's combined root-origin handler is cast before it is stored
- CyclicBolt.RestoreState: a saved breech round is cast to ItemDef before its Unity null test. Breech.UpdateRoundTransform: the round's z span is taken on both paths of the keyframe equality test
- CyclicBoltHandle.BoltTargetPos: the finally of the bolt handle loop only disposes a non-null enumerator, and no placeholder is left in the method
- FireControlGroup.UpdateCyclic: the open bolt disconnector reads the bolt's PosNrm before testing the range ends for equality
- Hammer.UpdateGrabPoint: both inlined position remaps take their span on both paths of their equality test
- GridStorage.RestoreState: the saved items list is read again after every item, on every path
- Haptic.PlayHaptic(float, float, Handedness) and StopHaptics: a missing controller or clip player throws on the Quest paths
- MagazineCarrierLifter.RestoreState: each round's asset is cast to ItemDef before the Unity null test
- MagazinePalming: the compound body delegates are cast in Awake and OnDestroy, and CheckForPalmableMagazine reads the hand before the handedness test
- MeleeBlade.ChangeCutToSlice: the cut's joint is taken with a ConfigurableJoint type test
- OpticAnimatedComponent.Awake and OnDestroy: each combined or removed delegate is cast before it is stored
- OverlappingGrabPoint.Start: both combined delegates are cast before they are stored
- Pocket.RestoreState: the saved state is cast to Pocket.SavedState right after the null test, before the virtual pocket test and before the stored item is destroyed
- QDMuzzleInteraction.RestoreState and Awake: the saved state is cast before the hasThreadedComponent test, and the combined OnShot delegate is cast, not `as`
- RevolverEjectorTrigger.OnTriggerEnter: the player's hand lookup is made, so a missing player stops the method before an ejection starts
- SelfLoadingFirearmChamberIndicator.Update: the bolt position is read, and the bolt null-checked, before the range ends are compared
- StickyShoe.RipOutOfHand: the interactable's holding hands list is read again after the collision mode change
- WeenieMeathack.Update: the enable step's two compares take the machine code's arms for NaN

## Projectiles, hits, and physics

- ResolveHitsJob.Execute: every hit event takes its time from the step, the depth of several hits in one step is seeded as in the game, and a shattering round picks 3 or 4 shards with the game's random draw
- ProjectileCbHitSend.Distribute: the default impact effect's spawn is inside its empty catch (System.Exception) again
- ColliderBoundsCache.CalculateCapsule: the half segment is Mathf.Max(0f, height - 2 radius), which keeps NaN and -0
- Math.GetTrajectoryWithAngle: the 4.2 fallback runs when either speed term is NaN
- PhysicsUtility.MomentOfInertia: an exception from the collider loop is rethrown with its stack trace kept
- VfxManager.Start: an exception in the impact effect warm-up goes through the builder's SetException with the state at -2 and the warm-up root cleared
- KinematicCharacterMotor.UpdatePhase1: a NaN in the z of BaseVelocity or of the attached rigidbody's velocity resets that velocity, like x and y
- MeshCutter.Box.Contains: m30 and m31 of the divisor are read from the inverse matrix
- PlayerHitVFXController.HandlePlayerHit: the hit timer is reset after the vignette's null check
- BackwardRayJob.Execute: the cast profiler sample ends in a finally
- BallisticFreezeSystem.OnUpdate: both Temp entity lists and both query enumerators are disposed in finally blocks
- ProjectileEvent.InsideCollider: the object for the id is returned without a type check
- ProjectileMaterialStack.Collider: the object for the id is returned without a type check
- RaycastHitComparer.Compare: the two rounded distances are compared with float.CompareTo

## Enemies

- SosigLinkManagerVerticalSlice.DespawnCoroutine: the 20 s wait, then the visibility loop and the destroy
- SosigLinkVerticalSlice.OnCollisionEnter: the hit gets the contact's normal and the collision's relative velocity
- AILinkedComponent.Get<T>: the linked component is cast to T, not taken with 'as'
- SosigBody.TookDamage / UpdateJoints: the NaN pain log runs for a NaN pain value, and every joint link is dereferenced before the index tests
- SosigBrain.GetMyWeapons: the dead placeholder after the weapon scan is removed
- AIManager.SosigPreload.Release: the async method's catch (state -2, SetException) and the request loop's finally are back
- FacilitySosig.GrindAndReplace: errors in the body are logged ("Error during GrindAndReplace." and the exception) and the async method completes, with the builder's own catch around it
- SecuritySystem.SpawnAlertSosigs: the responders' distance comparer returns Single.CompareTo of two float locals, so NaN distances sort as in the game
- SosigGun.TryToFire: the collider loop's bounds-check failure throws IndexOutOfRangeException instead of decompiler placeholders
- SosigHands.Init: the combined onTakeDamage delegate is cast, not `as`
- SosigSkeleton.CalculateBounds: an exception from the bone loop passes on with its stack trace after EndSample
- SosigVerticalSlice.Update: the aiming hand blends with Quaternion.Lerp
- EndUpdates (IFE_159654093_0 and _1 Enumerator.get_Current): both Current getters return the resolved chunk's element
- SensorCortex.UpdateDatabase: the Temp list of forgotten entities is disposed in a finally at the end of the method
- UpdateSensorsSystem.AddSensorObservations.Execute: the observed child part is picked with the random state from before the step, as Random.NextInt does
- SosigNPCConversationRuntime.TryGetNextAvailableStoryWorkOrder's predicate: the captured data is dereferenced before the candidate's reference is tested
- SosigLinkManagerVerticalSlice.UpdateJoints: every link is null-checked on each pass

## Facility and level generation

- FacilityMap3D.ConstructMap: the time-sliced next-frame call is made, not awaited
- GridShifterGraph.ClosestPointOnEnabledGraphLocal: the column advances past a disabled right edge
- CampaignItem.Setup / OnDestroy: the combined and removed delegates are cast to Action<FacilityCampaign> instead of tested with as
- DailyRun.GetDailyRunInfo / GetDailyRunResults: the played read is inside GetDailyRunInfo's catch, and GetDailyRunResults has its fetch catch (logs "[DailyRun] Failed to fetch leaderboard data: {0}") and its method catch (state -2, results cleared, SetException)
- Facility.PlayerDied: the game mode extension's OnRunFinished runs inside its try / catch (Exception) with Debug.LogError, and death always goes on to the scoreboard, the run history, and ClearInProgressRun
- FacilityFreePlayScreen.Start: the three combined campaign, loadout, and level handlers are cast before they are stored
- FacilityMap3D.UpdateExploration: the exploration work runs inside try / catch (Exception), which logs the error message and the exception with the map as context, updatingExploration is cleared after it on both paths, and the state machine sits inside the builder's catch (SetException)
- FacilityScore.GetBonusScore: the weather asset is cast to FacilityWeatherDef before its Unity null test
- FacilityScoreboard.Start: the extracted loot grid is shown inside try / catch (Exception) with its two error logs, and the scoreboard goes on. SetUpCampaignScoreboard: a null baked level throws a null reference after its log when the current level is set
- FetchQuest.Start: the objectives array's length (its null check) is taken before the work order asset is read
- HallwayContents: Prop.GetItem resolves the item reference in place, so its cached asset stays in the prop. SpawnInvisibleLights reads the light's color before the intensity and softness stores
- FacilityMenuPage.SetLoadout: the loadouts array is dereferenced first
- LevelLayoutUtils: GenericLootSpawner.Spawn catches and logs an exception and completes. EdgesToHallways and TryToSpawnItemInContainer read b.id and the entry's loot class before their tests
- GridLevelGenerator: the lost exception handling of RoomLoader.Load, GenerateAsync, RealizeHallChunks, and UpdateRuntimeLighting is back
- LevelLayoutCreator.DrawLevelGridGizmos: hallway and empty cell cubes at their own row, and the room box depth without a placeholder
- LevelLayoutCreatorBigRandom.PreBakeHallLighting: the first layer is read before the hall assets
- LevelLayoutCreatorBitmap.PostGenerateLevel: the first layer is read before the hall contents
- LevelLayoutCreatorHabs.CreateLevelLayout: the hall noise loop disposes its enumerator in a finally
- LevelLayoutCreatorLinear2Layer.PreBakeHallLighting: level.layers[0] is read (discarded) right after the DeterministicRandom, as in the game
- LevelLayoutCreatorLoop.PreBakeHallLighting: level.layers[0] is read (discarded) right after the DeterministicRandom, as in the game
- LevelLayoutCreatorSimpleBranch.PreBakeHallLighting: level.layers[0] is read (discarded) right after the DeterministicRandom, as in the game
- LevelLayoutCreatorSimpleLinear.PreBakeHallLighting: level.layers[0] is read (discarded) right after the DeterministicRandom, as in the game
- LootPoint: SpawnLootAsync has its async catch (state -2, SetException), and TryPackLoot's size order uses Single.CompareTo
- RoomProfile.Entrance: GetCoordOutsideEntrance returns position + DirectionVec, and CalculateHoleTriangles reads Mesh.vertices once per triangle corner
- PROccludable: the OnVisibilityChanged accessors cast the combined delegate with a throwing cast, and the child renderer filter has no null guard, as in the game
- PlayerRadiationReceiver.UpdateRadiationIntensity: the wearable slot foreach's finally only skips Dispose for a null enumerator, with no placeholder
- Scanr.UpdateDisplay and UpdateVFX: the boot-up frame is indexed on both paths, and the unscanned points loop rethrows the same exception
- ShootYourWayOut.TargetHit: the right door gets one 14 s tween, and the follow-up callback is added to that tween
- GridShifterGraph: the up-edge row of ClosestPointOnEnabledGraphLocal and the right-edge column and up-edge row of OnDrawGizmos advance on every path
- ReflectorProbe.ClearOvertime: the second step makes the mirror texture active before the clear
- GridLevelGenerator.GenerateAsync: the final state, the five field clears, and SetResult run after the outer catch
- HallTileLightProbes.GetWorldSpaceProbePosition: the transform is read before the probe position
- LevelLayoutUtils.InjectRoom: the room's first entrance is read before the first layer
- FacilityMap3D.MapMeshRoom.WriteExploration: the vertex is reached before the falloff test

## Objectives, challenges, and lessons

- EventTracker.IsEventValid: the sosig filter
- SL_Manager.SetupStepButtons: the step button's component is fetched as SL_StepButton
- Challenge_Manager: CompleteChallenge keeps the save component when the score update throws. GetBaySpawnPoint logs the bay type by its own name. EditChallenge, SaveChallenge, and OnDrawGizmos read their fields instead of Rewind placeholders
- EventFilter.GetFilteredPrepositions: each object type returns its preposition list instead of throwing
- EventTracker.IsEventValid: empty SosigIdentity data throws NullReferenceException before the loop, and the outer catch's dead foreign-exception placeholders are gone
- WorkOrderButton.SetupButton: the display's selected work order is read before the highlight condition
- WorkOrderDataSource.ReturnObject: a cached item found for the returned cell is cleaned up
- SL_Category.UpdateLessonButtons: the sub-category length is read before the header flag for hasSubCategory
- SL_Lesson.LessonScript: the step's update condition is cast to ICondition
- SL_StepButton.LoadStep: calls the parent lesson's empty LoadSceneStep with the step index, with its null check
- SL_Manager.Start: the unreachable interface-dispatch search is removed, and Start and OnDestroy read the settings singleton once
- Challenge_Manager.GetChallengeScore, ClearProgress, IsChallengeComplete, LoadDefinitions, LoadChallenge(ChallengeDefinition): the unreachable interface-dispatch searches are removed
- WorkOrderManager.OnAwake and ReloadWorkorders: the unreachable interface-dispatch searches are removed

## Menus and screens

- InVentO.ChangePage: the page change's direction is -1 for an earlier page
- WienRpediaPageView.UpdateVisibleDefs: each link's info is copied whole
- MenuDropdownInput.Setup: each enum setting's caption is its value's own name
- GraphicsSetter.delayedSetting: the render pipeline asset is taken with 'as', so a non-URP pipeline throws NullReferenceException as on Quest
- ScenePaletteResources.PopulateLookupMap: Enum.GetValues is cast to IconType[], not taken with 'as'
- LinkElement.Try: returns whether the first measured width is not NaN
- DebugSettings.SendDebugReport: the report's catch (Debug.LogError, LogWatcher.ForceFlushLog), the builder's catch (SetException), and both loops' finally are back
- IMenuLinkableObject.EnumData.Init: the enum values are cast to int[]
- LinkedObjectMenuField_BaseZero.Awake and OnDestroy: the slider delegates are cast
- MenuToggleableVisuals.ToggleableObject.OnValidate: new states with nothing to copy are State.Default
- StartupLoadingScreen.LoadingSequence: a failed boot is caught and logged as "Loading screen failed: " plus the exception, and the method completes
- AudioUsagePanel.UpdateText: the three usage columns are formatted on this
- RenderDebugToggler.PrintDebugData: each stats table child is cast to a row before its hidden test
- SoundTester's static constructor: the enum values array is cast
- VendOS Extensions: the static constructor casts its five enum arrays, and GetMetadata null checks the spawner def before it returns from the spawner body
- ItemSpawner.InitializeProvider: a failed directory provider start is logged with Debug.LogError and the Awaitable completes. The builder's catch (SetException) is back
- VaultSceneSavePanel.ScanLoadout: the objects line prints the list's count
- RecyclrCapacityPanel.UpdateCurrencyValues: a canceled frame wait ends the task quietly, and other faults complete the Awaitable through SetException
- WienRpedia.ApplyState: the tag view's Initialize is called after the page view's
- WearableMenuSlot: UpdateVisuals null checks the stored item's def when the slot is occupied, and Clicked reads the menu after the removal
- WristMenuNotificationPanel.HandleActivitiesChanged: the saved activities loop disposes its enumerator in a finally and lets the exception go on unchanged
- WristMenuStatusEffectIcon.Setup: the sprite load runs in its try / catch (Exception) that logs the failure, inside the async builder's catch

## Saving, content, sound, and online services

- Audio: GetOcclusionFromPlayer makes one linecast and passes its result. GetBankLanguage dereferences the audio language setting
- OnlineServices.BeginAuth: the state machine's three exception handlers are back
- Platform.InitializePlatform: a failed platform start is logged ("Failed to initialize platform: " + message) and the async method completes, with the builder's own catch around it
- Player: _detected is volatile, and the GetAllStorables Dispose and the GetAllStoredItems fault handler rethrow with the stack trace kept
- ExternalReferenceKeyedDictionaryConverter.WriteJson and ReadJson: the three IDictionary conversions are casts, and WriteJson reads each entry's Current once
- ObjectSerialization: RestoreObjects looks up each affixed body with GetObjectFromIndex and reads every body's multiGrabProfile, and RestoreObjectsAsync and RestoreScene log the game's error line before passing a failure on
- SavedPlayerState.GetEquippedItems: the iterator's exit returns its result without the dead decompiler placeholder
- ItemDb.RegenerateDb: both loops dispose their enumerator in a finally and an exception keeps its stack trace
- PackedFile.TryGetFileEntries and GetFileEntries: a header shorter than five bytes throws IndexOutOfRangeException before the signature test
- MetaPlatform: the decompiler's placeholders in BeginInstallDlc, InitializeAsync, ThreadWorker, and GetOVRHandTracking become what the machine code does
- ScoreSync.PrimeInternalAsync: a failed prime is logged as a warning and the task completes. The builder's own catch faults the task otherwise
- Footlong.Platforms.Meta.Utils.GetAwaiter<T>: the completion source is stored in the closure and read back from it
- ItemSosigWearableDef.LinkMaterialOverride: GetAsset is called on the chosen field itself
- WeightedRandomSelector.RandomMath.BuildCumulativeDistribution(float[]): the last element is set to 1
- ScoreSync.<Await>d__8.SetStateMachine: only the builder call is left

## Animation library

- TweenManager.GetSequence: a pooled sequence is cast right after Pop, before AddActiveTween and the pool count decrement
- LinearDecoder.SetTimeToLengthTables: the first waypoint is read before the count test, so an empty waypoint array throws as on Quest
- Path.GetDrawPoints: the waypoint count is read before the path type test
- StringPluginExtensions.ScrambleChars: one random index per element and a true swap

## Geometry and mesh libraries

- BezierQuadratic.GetSecondDerivativeVec(float): passes its t instead of a placeholder that threw
- ConstrainedDelaunaySloan.AddConstraints: the triangulation's edges are read before the constraint count test
- CutMeshWithPlane.CutMesh and FillHoles: the triangles are built from their real corners
- EarClippingHoleMethods.FindReflectVertices: the hull vertex index advances on both paths
- HalfEdgeFace3.GetEdges: the next edge is read before the safety counter test
- HalfEdgeHelpMethods.FlipTriangleEdge and SplitTriangleFaceAtPoint: the vertices the machine code checks first are read first
- MarchingSquares.GenerateMesh: each square is read from the grid instead of a placeholder that threw
- SquareGrid(float[,], float): builds the control node and square grids instead of placeholders that threw
- Shapes.Arrow: the arrow head triangle is added to the set
- MeshSimplification_QEM.Simplify and CalculateQMatrix: each edge gets its start vertex's quadric, and a NaN normal z skips the triangle
- MyQuaternion.Forward, Right, Up, and both RotateVector overloads: each returns the quaternion times the vector as a MyVector3
- OrientedPlane3.Position and Normal: return the plane transform's position and up vector
- RemoveUnwantedTriangles.RemoveFlatTetrahedrons: the new triangle's three edges are linked through the mesh data
- SutherlandHodgmanModified.ClipPolygonInverted: each edge case adds its points with List.Add in the machine code's order
- _TransformBetweenDataStructures.Triangle3ToMesh: each triangle's three indices are added with List.Add
- QuickHull3D.setPoints (both overloads): each vertex's point is set before its index
- RigidColliderCreator.UpdateCollider: the found collider is tested with `as`
- SphereUtils.ExactSphere4: the four-point sphere is computed instead of throwing
- Utils.CreateSkewableTRS: a child's matrix is its parent's matrix times its local TRS
- Heap.SortUp: rebuilt from its shared machine code

## Localization library

- Example_LocalizedString.Start: the last two logs run and no placeholder throws
- GoogleLanguages.GetPluralType: plural rule 8 (Polish) gives Plural again for n % 100 of 12 to 14
- GoogleTranslation.GetQueryResult: a query with results returns its translation
- LocBasePersistentStorage.SaveFile, LoadFile, DeleteFile, and HasFile: the resolved file name is kept in fileName, used for the file call, and logged when it fails
- LanguageSourceData: Import_CSV reads its header and row cells, returns string.Empty or the bad-format text, and reads the language count before the term count. UnloadLanguage lets an exception in its term loop through without flagging the language. GetSourcePlayerPrefName converts the owner with as
- LocalizationManager.RegisterSceneSources and DoLocalizeAll: the FindObjectsOfTypeAll results are cast, not converted with as
- RTLFixerTool.RemoveTashkeel: a shadda after a fatha, damma, or kasra combines with that same mark
- JSONArray GetEnumerator / Childs iterators (MoveNext): an exception in the body runs the iterator's Dispose and then the rethrow
- JSONClass GetEnumerator / Childs iterators (MoveNext): an exception in the body runs the iterator's Dispose and then the rethrow
- JSONNode DeepChilds iterator (MoveNext): an exception in the body runs the iterator's Dispose and then the rethrow
- StringObfucator.XoREncode: the password's length is read before the empty-input test
- CallbackNotification.OnModifyLocalization: the translation is fetched before MainTranslation is read
- ResourceManager.LoadFromResources: the catch logs the path as it stands

## Serialization library

- ColumnGroupAttribute.CombineValuesWith: the other attribute is cast once, at entry, before Columns is read
- ColumnSize.ToString: an unknown column type returns base.ToString()
- ResponsiveButtonGroupAttribute.CombineValuesWith: only a null parameter returns early
- ArchitectureInfo.SetRuntimePlatform: platforms up to 19 compute their bit before the 0xE2600 whitelist test
- ArrayFormatterLocator.TryGetFormatter: the created formatters are cast to IFormatter, and a failed creation is rethrown with `throw. ` inside its catch
- ColorBlockFormatterLocator.TryGetFormatter: the created formatter is cast to IFormatter
- DebugContext: logger, loggingPolicy, and errorHandlingPolicy are volatile
- DelegateFormatterLocator.TryGetFormatter: the created formatter is cast to IFormatter
- FormatterLocator.GetFormatterInstance: the created formatter is cast, not type-tested
- GenericCollectionFormatterLocator.TryGetFormatter: the created formatter is cast, not type-tested
- ISerializableFormatterLocator.TryGetFormatter: the created formatter is cast, not type-tested
- KeyframeFormatter static constructor: the emitted formatter is cast to IFormatter<Keyframe>, not type-tested
- SelfFormatterLocator.TryGetFormatter: the created formatter is cast, not type-tested
- UnitySerializationUtility.DeserializeUnityObject: the prefab's own serialized bytes are tested, and the byte overload's three using regions end in finally blocks
- Sirenix.Serialization TypeExtensions: FloatEqualityComparer and DoubleEqualityComparer say two NaN values are equal, and GetCastMethod disposes its second loop's enumerator in a finally
- WeakColorBlockFormatter.SerializeImplementation: each color property is read once
- WeakGenericCollectionFormatter.SerializeImplementation: the value is cast to IEnumerable
- WeakListFormatter.DeserializeImplementation: the created instance is cast to IList
- WeakQueueFormatter.DeserializeImplementation: the value is cast to ICollection before it is registered
- WeakSelfFormatterFormatter.DeserializeImplementation and SerializeImplementation: the value is cast to ISelfFormatter
- WeakSerializableFormatter constructor lambda: the uninitialized object is cast to ISerializable
- DefaultLoggers.UnityLogger: the lazily created unityLogger field is volatile
- GlobalSerializationConfig.OnInspectorGUI: the help box style gets its 7-pixel padding
- DeepReflection.SlowGetMemberValue / SlowSetMemberValue: an array element step tests the instance with `as Array`
- TypeExtensions (Sirenix.Utilities): Float/DoubleEqualityComparer treat two NaNs as equal, and GetCastMethod's second loop disposes its enumerator in a finally
- DeepReflection.CreateWeakInstanceValueGetter<TResult>: the slow getter is stored in the closure, and the closure's lambda returns its value as TResult

## Across the whole game

- A reference declared after a jump label is declared at the start of its block, 16 places in 8 files. This is what broke the break-action sound and the scoreboard Destination line
- A negation is written as a negation, not as a subtraction from zero, so a zero result keeps its sign. 749 places
- Single precision math calls use the single precision function, so results match to the last digit. 1,266 places
- Combined and removed event handlers are cast the way the compiler does it. 157 places
