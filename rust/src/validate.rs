//! Explicit chain validation. Partial resolver output can still be rendered.

use alloc::vec::Vec;

use crate::{Chain, ElementType, Item, Registry, selectors};

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Problem {
    pub index: usize,
    pub kind: ProblemKind,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum ProblemKind {
    AnchorPosition,
    MissingStep,
    DevicePath,
    NamespaceSelection,
    DriverType,
    UnknownDriver,
    ExpectedRoot,
    NestedRoot,
    InputType,
    Selector(selectors::Problem),
}

impl ProblemKind {
    pub fn is_error(&self) -> bool {
        *self != Self::UnknownDriver
    }
}

impl Chain {
    pub fn validate(&self, registry: &Registry) -> Vec<Problem> {
        use ElementType::{Dat, Dev, Ns};
        let mut problems = Vec::new();
        let mut flowing = None;
        for (index, item) in self.0.iter().enumerate() {
            let mut report = |kind| problems.push(Problem { index, kind });
            let Item::Element(element) = item else {
                if index != 0 {
                    report(ProblemKind::AnchorPosition);
                }
                flowing = None;
                continue;
            };
            let inputs = if element.driver.is_empty() {
                Some(&[Dat][..])
            } else if let Some(inputs) = registry.inputs(element.type_, &element.driver) {
                Some(inputs)
            } else {
                report(if registry.find_by_name(&element.driver).is_empty() {
                    ProblemKind::UnknownDriver
                } else {
                    ProblemKind::DriverType
                });
                None
            };
            if element.type_ == Dev {
                if element.driver == "unknown" {
                    report(ProblemKind::MissingStep);
                }
                if !element.name.is_empty() {
                    report(ProblemKind::DevicePath);
                }
            }
            if element.type_ == Ns && index + 1 < self.0.len() && element.name.is_empty() {
                report(ProblemKind::NamespaceSelection);
            }
            if let Some(problem) = selectors::check_selector(element) {
                report(ProblemKind::Selector(problem));
            }
            match inputs {
                Some(inputs) if index == 0 && !inputs.is_empty() => {
                    report(ProblemKind::ExpectedRoot)
                }
                Some([]) if index != 0 => report(ProblemKind::NestedRoot),
                Some(inputs)
                    if index != 0 && flowing.is_some_and(|kind| !inputs.contains(&kind)) =>
                {
                    report(ProblemKind::InputType);
                }
                _ => {}
            }
            flowing = Some(if element.type_ == Ns {
                Dat
            } else {
                element.type_
            });
        }
        problems
    }
}
