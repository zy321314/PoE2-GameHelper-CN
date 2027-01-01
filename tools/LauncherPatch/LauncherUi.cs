using System.Text.RegularExpressions;
using Mono.Cecil;
using Mono.Cecil.Cil;

// Embed translations in the existing launcher. No extra DLL, project file, network
// service or change to the update source, signature checks or installation code.
internal sealed class LauncherUi(ModuleDefinition module, Catalog catalog)
{
    readonly TypeDefinition loc = module.GetType("Launcher.LauncherLocalization");
    readonly TypeDefinition form = module.GetType("Launcher.UpdateForm");
    readonly TypeDefinition language = module.GetType("Launcher.LauncherLanguage");
    readonly MethodReference[] refs = module.GetMemberReferences().OfType<MethodReference>().ToArray();
    FieldDefinition Current => loc.Fields.Single(f => f.Name == "language" && f.IsStatic);
    MethodDefinition L => loc.Methods.Single(m => m.Name == "L" && m.IsStatic && m.Parameters.Count == 2);
    MethodDefinition Method(TypeDefinition type, string name) => type.Methods.Single(m => m.Name == name);
    MethodReference Ref(string fullName) => refs.First(m => m.FullName == fullName);
    FieldDefinition Field(string name) => form.Fields.Single(f => f.Name == name);

    public void Apply()
    {
        CheckOriginalCalls();
        if (language.Fields.Count != 3 || !Equals(language.Fields.Single(f => f.Name == "English").Constant, 0)
            || !Equals(language.Fields.Single(f => f.Name == "German").Constant, 1) || loc.Methods.Any(m => m.Name == ".cctor"))
            throw new InvalidDataException("Review language defaults in the new launcher");
        language.Fields.Add(new FieldDefinition("Chinese", language.Fields.Single(f => f.Name == "German").Attributes,
            language) { Constant = 2 });
        var init = new MethodDefinition(".cctor", MethodAttributes.Private | MethodAttributes.Static |
            MethodAttributes.HideBySig | MethodAttributes.SpecialName | MethodAttributes.RTSpecialName, module.TypeSystem.Void);
        loc.Methods.Add(init);
        var il = init.Body.GetILProcessor();
        il.Emit(OpCodes.Ldc_I4_2);
        il.Emit(OpCodes.Stsfld, Current);
        il.Emit(OpCodes.Ret);

        il = Reset(Method(loc, "ToggleLanguage"));
        il.Emit(OpCodes.Ldsfld, Current);
        il.Emit(OpCodes.Ldc_I4_1);
        il.Emit(OpCodes.Add);
        il.Emit(OpCodes.Ldc_I4_3);
        il.Emit(OpCodes.Rem);
        il.Emit(OpCodes.Stsfld, Current);
        il.Emit(OpCodes.Ret);
        il = Reset(Method(loc, "get_LanguageToggleLabel"));
        var english = Instruction.Create(OpCodes.Ldstr, "Deutsch");
        var german = Instruction.Create(OpCodes.Ldstr, "简体中文");
        il.Emit(OpCodes.Ldsfld, Current);
        il.Emit(OpCodes.Brfalse, english);
        il.Emit(OpCodes.Ldsfld, Current);
        il.Emit(OpCodes.Ldc_I4_1);
        il.Emit(OpCodes.Beq, german);
        il.Emit(OpCodes.Ldstr, "English");
        il.Emit(OpCodes.Ret);
        il.Append(english);
        il.Emit(OpCodes.Ret);
        il.Append(german);
        il.Emit(OpCodes.Ret);

        var translate = CreateTranslator();
        il = Reset(L);
        var de = Instruction.Create(OpCodes.Ldarg_1);
        il.Emit(OpCodes.Ldsfld, Current);
        il.Emit(OpCodes.Ldc_I4_1);
        il.Emit(OpCodes.Beq, de);
        il.Emit(OpCodes.Ldarg_0);
        il.Emit(OpCodes.Call, translate);
        il.Emit(OpCodes.Ret);
        il.Append(de);
        il.Emit(OpCodes.Ret);

        // The final return handles announcements with no German half. Bilingual
        // entries already use L. Leave the original English/German logic intact.
        var resolve = Method(module.GetType("Launcher.ChangelogLocalization"), "ResolveLine");
        var last = resolve.Body.Instructions[^1];
        if (last.OpCode != OpCodes.Ret || last.Previous.OpCode != OpCodes.Ldloc_0)
            throw new InvalidDataException("Review the changelog fallback");
        resolve.Body.GetILProcessor().InsertBefore(last, Instruction.Create(OpCodes.Call, translate));
        PatchForm();
    }

    static ILProcessor Reset(MethodDefinition method)
    {
        method.Body = new MethodBody(method);
        return method.Body.GetILProcessor();
    }

    void CheckOriginalCalls()
    {
        int literals = 0, dynamicCalls = 0;
        foreach (var method in module.GetTypes().SelectMany(t => t.Methods).Where(m => m.HasBody))
        foreach (var call in method.Body.Instructions.Where(i => i.OpCode == OpCodes.Call && i.Operand == L))
        {
            if (call.Previous.OpCode != OpCodes.Ldstr || call.Previous.Previous.OpCode != OpCodes.Ldstr)
            {
                dynamicCalls++;
                continue;
            }
            var key = (string)call.Previous.Previous.Operand;
            if (!catalog.ui.ContainsKey(key)) throw new InvalidDataException("New launcher text: " + key);
            literals++;
        }
        // Remote notices, bilingual lines and interpolated strings are checked
        // with actual WinForms states and template round trips in LauncherTests.
        if (dynamicCalls != 19 || literals == 0)
            throw new InvalidDataException($"Review launcher L calls: {literals} literals, {dynamicCalls} dynamic");
        Console.WriteLine($"Launcher captions: {literals} static and {dynamicCalls} dynamic call sites.");
    }

    MethodDefinition CreateTranslator()
    {
        var translator = new MethodDefinition("__CnTranslate", MethodAttributes.Assembly | MethodAttributes.Static,
            module.TypeSystem.String);
        loc.Methods.Add(translator);
        translator.Parameters.Add(new ParameterDefinition(module.TypeSystem.String));
        var il = translator.Body.GetILProcessor();
        var fallback = Instruction.Create(OpCodes.Ldarg_0);
        il.Emit(OpCodes.Ldsfld, Current);
        il.Emit(OpCodes.Ldc_I4_2);
        il.Emit(OpCodes.Bne_Un, fallback);
        il.Emit(OpCodes.Ldarg_0);
        il.Emit(OpCodes.Brfalse, fallback);
        var equals = Ref("System.Boolean System.String::Equals(System.String,System.String,System.StringComparison)");
        foreach (var (key, value) in catalog.ui.Concat(catalog.history))
        {
            var next = Instruction.Create(OpCodes.Nop);
            il.Emit(OpCodes.Ldarg_0);
            il.Emit(OpCodes.Ldstr, key);
            il.Emit(OpCodes.Ldc_I4, (int)StringComparison.OrdinalIgnoreCase);
            il.Emit(OpCodes.Call, equals);
            il.Emit(OpCodes.Brfalse, next);
            il.Emit(OpCodes.Ldstr, value);
            il.Emit(OpCodes.Ret);
            il.Append(next);
        }
        // Match whole messages only. Numeric fields are bounded. File paths and
        // multiline diagnostics are captured verbatim, including literal '$' / '{}'.
        var regex = Ref("System.Boolean System.Text.RegularExpressions.Regex::IsMatch(System.String)").DeclaringType;
        var replace = new MethodReference("Replace", module.TypeSystem.String, regex) { HasThis = false };
        for (int i = 0; i < 3; i++) replace.Parameters.Add(new ParameterDefinition(module.TypeSystem.String));
        var startsWith = Ref("System.Boolean System.String::StartsWith(System.String,System.StringComparison)");
        var result = new VariableDefinition(module.TypeSystem.String);
        translator.Body.Variables.Add(result);
        translator.Body.InitLocals = true;
        foreach (var (key, value) in catalog.templates)
        {
            var prefix = key[..key.IndexOf('{')];
            if (prefix.Length == 0) throw new InvalidDataException("A template must have a literal prefix");
            var next = Instruction.Create(OpCodes.Nop);
            il.Emit(OpCodes.Ldarg_0);
            il.Emit(OpCodes.Ldstr, prefix);
            il.Emit(OpCodes.Ldc_I4, (int)StringComparison.Ordinal);
            il.Emit(OpCodes.Callvirt, startsWith);
            il.Emit(OpCodes.Brfalse, next);
            var parts = Regex.Split(key, @"\{\d+\}");
            var pattern = @"\A" + Regex.Escape(parts[0]);
            for (int i = 1; i < parts.Length; i++)
            {
                // A free-form field is allowed only as the last item after a newline.
                pattern += i == parts.Length - 1 && parts[i - 1].EndsWith('\n') && parts[i].Length == 0
                    ? @"([\s\S]*)" : @"([0-9A-Za-z.+_-]{1,64})";
                pattern += Regex.Escape(parts[i]);
            }
            var format = Regex.Replace(value.Replace("$", "$$"), @"\{(\d+)\}",
                m => "$" + "{" + (int.Parse(m.Groups[1].Value) + 1) + "}");
            il.Emit(OpCodes.Ldarg_0);
            il.Emit(OpCodes.Ldstr, pattern + @"\z");
            il.Emit(OpCodes.Ldstr, format);
            il.Emit(OpCodes.Call, replace);
            il.Emit(OpCodes.Stloc, result);
            il.Emit(OpCodes.Ldloc, result);
            il.Emit(OpCodes.Ldarg_0);
            il.Emit(OpCodes.Beq, next);
            il.Emit(OpCodes.Ldloc, result);
            il.Emit(OpCodes.Ret);
            il.Append(next);
        }
        il.Append(fallback);
        il.Emit(OpCodes.Ret);
        return translator;
    }

    void PatchForm()
    {
        var ctor = Method(form, ".ctor");
        var ok = ctor.Body.Instructions.Single(i => i.OpCode == OpCodes.Ldstr && (string)i.Operand == "OK");
        var il = ctor.Body.GetILProcessor();
        var label = Instruction.Create(OpCodes.Ldstr, "OK");
        il.InsertAfter(ok, label);
        il.InsertAfter(label, Instruction.Create(OpCodes.Call, L));

        var setText = Ref("System.Void System.Windows.Forms.Control::set_Text(System.String)");
        var refresh = Method(form, "RefreshLocalizedUi");
        var phase = Field("phase");
        var helper = new MethodDefinition("__CnRefresh", MethodAttributes.Private | MethodAttributes.HideBySig, module.TypeSystem.Void);
        form.Methods.Add(helper);
        il = helper.Body.GetILProcessor();
        void Set(string field, string en, string de)
        {
            il.Emit(OpCodes.Ldarg_0);
            il.Emit(OpCodes.Ldfld, Field(field));
            il.Emit(OpCodes.Ldstr, en);
            il.Emit(OpCodes.Ldstr, de);
            il.Emit(OpCodes.Call, L);
            il.Emit(OpCodes.Callvirt, setText);
        }
        var end = Instruction.Create(OpCodes.Ret);
        var check = Instruction.Create(OpCodes.Nop);
        var download = Instruction.Create(OpCodes.Nop);
        il.Emit(OpCodes.Ldarg_0);
        il.Emit(OpCodes.Ldfld, phase);
        il.Emit(OpCodes.Brfalse, check);
        il.Emit(OpCodes.Ldarg_0);
        il.Emit(OpCodes.Ldfld, phase);
        il.Emit(OpCodes.Ldc_I4_3);
        il.Emit(OpCodes.Beq, download);
        il.Emit(OpCodes.Ldarg_0);
        il.Emit(OpCodes.Ldfld, phase);
        il.Emit(OpCodes.Ldc_I4_5);
        il.Emit(OpCodes.Bne_Un, end);
        Set("titleLabel", "Update unavailable", "Update nicht moeglich");
        Set("statusLabel", "Details:", "Details:");
        il.Emit(OpCodes.Ret);
        il.Append(check);
        il.Emit(OpCodes.Ldarg_0);
        il.Emit(OpCodes.Ldfld, Field("subtitleLabel"));
        // Preserve the installed version when changing the language.
        var version = new VariableDefinition(module.TypeSystem.String);
        helper.Body.Variables.Add(version);
        helper.Body.InitLocals = true;
        il.Emit(OpCodes.Ldarg_0);
        il.Emit(OpCodes.Ldfld, Field("appExePath"));
        il.Emit(OpCodes.Call, Method(module.GetType("Launcher.UpdateService"), "GetCurrentVersion"));
        il.Emit(OpCodes.Stloc, version);
        foreach (var prefix in new[] { "Installed: v", "Installiert: v" })
        {
            il.Emit(OpCodes.Ldstr, prefix);
            il.Emit(OpCodes.Ldloc, version);
            il.Emit(OpCodes.Call, Ref("System.String System.String::Concat(System.String,System.String)"));
        }
        il.Emit(OpCodes.Call, L);
        il.Emit(OpCodes.Callvirt, setText);
        Set("primaryButton", "OK", "OK");
        Set("secondaryButton", "Cancel", "Abbrechen");
        il.Emit(OpCodes.Ret);
        il.Append(download);
        Set("primaryButton", "Downloading update", "Update wird heruntergeladen");
        Set("secondaryButton", "Start without update", "Ohne Update starten");
        il.Append(end);

        // The ready state used the raw manifest. Apply the notice-aware
        // formatter used in ShowPrompt even without a language switch.
        var ready = Method(form, "ShowReadyToRestart");
        var readLines = ready.Body.Instructions.Single(i => i.Operand == Method(module.GetType("Launcher.UpdateOffer"), "get_Changelog"));
        if (readLines.OpCode != OpCodes.Callvirt || readLines.Previous.OpCode != OpCodes.Ldarg_1 ||
            readLines.Previous.Previous.OpCode != OpCodes.Ldarg_0 || readLines.Next.Operand != Method(form, "FillChangelogList"))
            throw new InvalidDataException("Review ready-to-install changelog rendering");
        ready.Body.GetILProcessor().InsertBefore(readLines.Previous, Instruction.Create(OpCodes.Ldarg_0));
        readLines.OpCode = OpCodes.Call;
        readLines.Operand = Method(form, "BuildChangelogLines");

        // Refresh otherwise overwrites the notice with the raw changelog.
        // Both prompt and ready states have already rendered their own lines.
        var historyCall = refresh.Body.Instructions.Single(i => i.Operand == Method(form, "FillHistoryBox"));
        var tabRead = refresh.Body.Instructions.Single(i => i.Operand == Field("changelogTabs")).Previous;
        if (tabRead.OpCode != OpCodes.Ldarg_0 || historyCall.Previous.OpCode != OpCodes.Ldarg_0
            || !refresh.Body.Instructions.Any(i => i.Operand == Method(form, "FillChangelogList")))
            throw new InvalidDataException("Review language refresh transitions");
        tabRead.OpCode = OpCodes.Br;
        tabRead.Operand = historyCall.Previous;
        var refreshIl = refresh.Body.GetILProcessor();
        var self = Instruction.Create(OpCodes.Ldarg_0);
        refreshIl.InsertAfter(historyCall, self);
        refreshIl.InsertAfter(self, Instruction.Create(OpCodes.Call, helper));

        // Do not replace an important migration warning in the signed manifest
        // with a same-version entry from the optional announcement history.
        var prefer = Method(form, "GetDisplayChangelogRaw");
        var first = prefer.Body.Instructions[0];
        var before = prefer.Body.GetILProcessor();
        before.InsertBefore(first, Instruction.Create(OpCodes.Ldarg_0));
        before.InsertBefore(first, Instruction.Create(OpCodes.Ldfld, Field("currentOffer")));
        before.InsertBefore(first, Instruction.Create(OpCodes.Brfalse, first));
        before.InsertBefore(first, Instruction.Create(OpCodes.Ldarg_0));
        before.InsertBefore(first, Instruction.Create(OpCodes.Ldfld, Field("currentOffer")));
        before.InsertBefore(first, Instruction.Create(OpCodes.Callvirt, Method(module.GetType("Launcher.UpdateOffer"), "get_MigrationNotice")));
        before.InsertBefore(first, Instruction.Create(OpCodes.Brfalse, first));
        before.InsertBefore(first, Instruction.Create(OpCodes.Ldarg_1));
        before.InsertBefore(first, Instruction.Create(OpCodes.Ret));
    }
}
